use std::sync::Arc;

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use raicho_protocol::contract_generated::{
    self as wire, BodyKind, CloseTransfer, CloseTransferName, Generation, Handle, MessageResultHtml, Operation,
    Outcome, ReadMessage, ReadMessageName, ReadTransfer, ReadTransferName,
};
use raicho_protocol::limits_generated::MAXIMUM_BODY_PART_BYTES;

use super::connector_backend::{ConnectorBackend, scoped, unscoped};
use super::contract::{AttachmentSummary, HtmlState, MailFailure, Message, Notice};
use crate::connector::{Connector, REQUEST_TIMEOUT};

/// Closes a transfer the read stopped pulling, including when the HTTP handler is dropped.
struct TransferGuard {
    connector: Arc<Connector>,
    generation: Generation,
    transfer: Option<Handle>,
}

impl Drop for TransferGuard {
    fn drop(&mut self) {
        let Some(transfer) = self.transfer.take() else {
            return;
        };
        let connector = Arc::clone(&self.connector);
        let generation = self.generation.clone();
        tokio::spawn(async move {
            let _ = connector.request(Some(&generation), close_transfer(transfer)).await;
        });
    }
}

fn close_transfer(transfer: Handle) -> Operation {
    Operation::CloseTransfer(CloseTransfer {
        name: CloseTransferName::CloseTransfer,
        transfer,
    })
}

impl ConnectorBackend {
    /// Reads a message and its body within one request deadline, so the browser's longer
    /// timeout always sees the answer. Dropping an unfinished read closes its transfer.
    pub(super) async fn read(&self, message: &str) -> Result<Message, MailFailure> {
        tokio::time::timeout(REQUEST_TIMEOUT, self.read_within(message))
            .await
            .unwrap_or(Err(MailFailure::BackendTimeout))
    }

    async fn read_within(&self, message: &str) -> Result<Message, MailFailure> {
        let (generation, handle) = unscoped(message)?;
        let operation = Operation::ReadMessage(ReadMessage {
            body: BodyKind::Plain,
            message: handle,
            name: ReadMessageName::ReadMessage,
        });
        let (generation, Outcome::MessageResult(result)) = self.request(Some(&generation), operation).await? else {
            return Err(MailFailure::BackendFailed);
        };
        let text = match result.body {
            Some(body) => Some(self.pull(&generation, body).await?),
            None => None,
        };
        Ok(Message {
            subject: result.subject.to_string(),
            author: result.author.to_string(),
            to: result.to.into_iter().map(String::from).collect(),
            cc: result.cc.into_iter().map(String::from).collect(),
            recipients_truncated: result.recipients_truncated,
            date: result.date.to_string(),
            text,
            html: match result.html {
                MessageResultHtml::None => HtmlState::None,
                MessageResultHtml::Available => HtmlState::Available,
                MessageResultHtml::Oversized => HtmlState::Oversized,
            },
            attachments: result
                .attachments
                .into_iter()
                .map(|attachment| AttachmentSummary {
                    id: scoped(&generation, &attachment.id),
                    name: attachment.name.to_string(),
                    content_type: attachment.content_type.to_string(),
                    size: attachment.size.unsigned_abs(),
                })
                .collect(),
            attachments_truncated: result.attachments_truncated,
            notices: result.notices.into_iter().map(notice).collect(),
        })
    }

    /// Pulls one chunk at a time and accepts the body only when every byte arrived as valid UTF-8.
    async fn pull(&self, generation: &Generation, body: wire::Transfer) -> Result<String, MailFailure> {
        let mut guard = TransferGuard {
            connector: Arc::clone(&self.connector),
            generation: generation.clone(),
            transfer: Some(body.transfer.clone()),
        };
        let size = usize::try_from(body.size).map_err(|_| MailFailure::BackendFailed)?;
        if size > MAXIMUM_BODY_PART_BYTES {
            return Err(MailFailure::BackendFailed);
        }
        let mut bytes = Vec::with_capacity(size);
        loop {
            let operation = Operation::ReadTransfer(ReadTransfer {
                name: ReadTransferName::ReadTransfer,
                offset: bytes.len() as i64,
                transfer: body.transfer.clone(),
            });
            let (_, Outcome::ChunkResult(chunk)) = self.request(Some(generation), operation).await? else {
                return Err(MailFailure::BackendFailed);
            };
            let decoded = STANDARD
                .decode(chunk.data.as_str())
                .map_err(|_| MailFailure::BackendFailed)?;
            if chunk.offset != bytes.len() as i64
                || bytes.len() + decoded.len() > size
                || (decoded.is_empty() && !chunk.last)
            {
                return Err(MailFailure::BackendFailed);
            }
            bytes.extend_from_slice(&decoded);
            if chunk.last {
                break;
            }
        }
        if bytes.len() != size {
            return Err(MailFailure::BackendFailed);
        }
        let text = String::from_utf8(bytes).map_err(|_| MailFailure::BackendFailed)?;
        // The connector closed the transfer with its last chunk.
        guard.transfer = None;
        Ok(text)
    }
}

fn notice(notice: wire::Notice) -> Notice {
    match notice {
        wire::Notice::Partial => Notice::Partial,
        wire::Notice::DecryptionFailed => Notice::DecryptionFailed,
        wire::Notice::TooLarge => Notice::TooLarge,
        wire::Notice::BodyTruncated => Notice::BodyTruncated,
    }
}
