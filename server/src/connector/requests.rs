use std::collections::HashMap;
use std::time::Duration;

use raicho_protocol::channel::Channel;
use raicho_protocol::contract_generated::{
    CloseTransfer, CloseTransferName, Generation, Handle, Operation, Outcome, Reply,
};
use raicho_protocol::diagnostics_generated::BackendError;
use raicho_protocol::limits_generated::{MAXIMUM_PENDING_REQUESTS, MAXIMUM_WIRE_INTEGER, REQUEST_TIMEOUT_MS};
use tokio::sync::{mpsc, oneshot};
use tokio::time::Instant;

use super::outbox::Outbox;
use super::{Connector, failure::Failure, wire};

#[cfg(test)]
mod tests;
mod unread;

use unread::Awaited;

pub const REQUEST_TIMEOUT: Duration = Duration::from_millis(REQUEST_TIMEOUT_MS as u64);

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum RequestFailure {
    Disconnected,
    StaleGeneration,
    Busy,
    Timeout,
}

pub(super) struct Exchange {
    operation: Operation,
    reply: oneshot::Sender<Result<Outcome, RequestFailure>>,
}

pub(super) type Queue = mpsc::Receiver<Exchange>;

pub(super) fn queue() -> (mpsc::Sender<Exchange>, Queue) {
    mpsc::channel(MAXIMUM_PENDING_REQUESTS)
}

struct Pending {
    reply: oneshot::Sender<Result<Outcome, RequestFailure>>,
    deadline: Instant,
}

// Only the session task writes to the socket, so it owns every request still awaiting a reply.
pub(super) struct Requests {
    next_identifier: u64,
    pending: HashMap<u64, Pending>,
}

impl Requests {
    pub fn new() -> Self {
        Self {
            next_identifier: 1,
            pending: HashMap::new(),
        }
    }

    pub fn has_room(&self) -> bool {
        self.pending.len() < MAXIMUM_PENDING_REQUESTS
    }

    pub fn deadline(&self) -> Option<Instant> {
        self.pending.values().map(|pending| pending.deadline).min()
    }

    pub fn send(
        &mut self,
        outbox: &Outbox,
        generation: &Generation,
        channel: &mut Channel,
        exchange: Exchange,
    ) -> Result<(), Failure> {
        if exchange.reply.is_closed() {
            return Ok(());
        }
        if self.next_identifier > MAXIMUM_WIRE_INTEGER as u64 {
            let _ = exchange.reply.send(Err(RequestFailure::Busy));
            return Err(Failure::new(BackendError::ServerBusy));
        }
        let identifier = self.next_identifier;
        self.next_identifier += 1;
        outbox
            .reserve()?
            .send(wire::request(generation, identifier, exchange.operation, channel));
        self.pending.insert(
            identifier,
            Pending {
                reply: exchange.reply,
                deadline: Instant::now() + REQUEST_TIMEOUT,
            },
        );
        Ok(())
    }

    pub fn expire(&mut self, outbox: &Outbox, generation: &Generation, channel: &mut Channel) -> Result<(), Failure> {
        let now = Instant::now();
        let expired: Vec<u64> = self
            .pending
            .iter()
            .filter(|(_, pending)| pending.deadline <= now)
            .map(|(identifier, _)| *identifier)
            .collect();
        for identifier in &expired {
            if let Some(pending) = self.pending.remove(identifier) {
                let _ = pending.reply.send(Err(RequestFailure::Timeout));
            }
        }
        for identifier in expired {
            outbox.reserve()?.send(wire::cancel(generation, identifier, channel));
        }
        Ok(())
    }

    pub fn complete(
        &mut self,
        outbox: &Outbox,
        generation: &Generation,
        channel: &mut Channel,
        reply: Reply,
    ) -> Result<(), Failure> {
        let identifier = reply.request_id.get();
        let ignored = match self.pending.remove(&identifier) {
            Some(pending) => pending.reply.send(Ok(reply.result)).err().and_then(Result::ok),
            // A reply can still arrive after its request expired and was cancelled.
            None if identifier < self.next_identifier => Some(reply.result),
            None => return Err(Failure::new(BackendError::UnexpectedMessage)),
        };
        match ignored.and_then(opened_transfer) {
            Some(transfer) => self.close_transfer(outbox, generation, channel, transfer),
            None => Ok(()),
        }
    }

    // Nobody pulls the transfer of an ignored reply, so the session closes it without awaiting the reply.
    // shortcut: the close is outside the outbox bound, so a full queue skips it until the extension's idle expiry,
    // wait for room instead if lingering transfers make new reads answer busy.
    fn close_transfer(
        &mut self,
        outbox: &Outbox,
        generation: &Generation,
        channel: &mut Channel,
        transfer: Handle,
    ) -> Result<(), Failure> {
        if self.next_identifier > MAXIMUM_WIRE_INTEGER as u64 {
            return Err(Failure::new(BackendError::ServerBusy));
        }
        let Ok(slot) = outbox.reserve() else {
            return Ok(());
        };
        let identifier = self.next_identifier;
        self.next_identifier += 1;
        slot.send(wire::request(
            generation,
            identifier,
            close_operation(transfer),
            channel,
        ));
        Ok(())
    }
}

fn close_operation(transfer: Handle) -> Operation {
    Operation::CloseTransfer(CloseTransfer {
        name: CloseTransferName::CloseTransfer,
        transfer,
    })
}

fn opened_transfer(outcome: Outcome) -> Option<Handle> {
    match outcome {
        Outcome::MessageResult(message) => message.body.map(|body| body.transfer),
        _ => None,
    }
}

impl Connector {
    /// Sends one operation over the active session, which must match `generation` when given.
    pub async fn request(
        &self,
        generation: Option<&Generation>,
        operation: Operation,
    ) -> Result<(Generation, Outcome), RequestFailure> {
        let (sender, active) = self.session(generation)?;
        let (reply, receiver) = oneshot::channel();
        sender
            .try_send(Exchange { operation, reply })
            .map_err(|error| match error {
                mpsc::error::TrySendError::Full(_) => RequestFailure::Busy,
                mpsc::error::TrySendError::Closed(_) => RequestFailure::Disconnected,
            })?;
        let mut awaited = Awaited::new(receiver, sender);
        // The session answers every request it sent by its deadline, so this bound covers only a queued one.
        match tokio::time::timeout(2 * REQUEST_TIMEOUT, awaited.receiver()).await {
            Ok(Ok(result)) => result.map(|outcome| (active, outcome)),
            Ok(Err(_)) => Err(RequestFailure::Disconnected),
            Err(_) => Err(RequestFailure::Timeout),
        }
    }

    /// Closes a transfer its reader stopped pulling. Unlike a request, it waits for room in a full queue.
    pub async fn close_transfer(&self, generation: &Generation, transfer: Handle) {
        if let Ok((requests, _)) = self.session(Some(generation)) {
            send_close(requests, transfer).await;
        }
    }

    fn session(&self, generation: Option<&Generation>) -> Result<(mpsc::Sender<Exchange>, Generation), RequestFailure> {
        let state = self.state.lock().expect("Connector state lock poisoned");
        let active = state.active.as_ref().ok_or(RequestFailure::Disconnected)?;
        if generation.is_some_and(|expected| *expected != active.generation) {
            return Err(RequestFailure::StaleGeneration);
        }
        Ok((active.requests.clone(), active.generation.clone()))
    }
}

async fn send_close(requests: mpsc::Sender<Exchange>, transfer: Handle) {
    let (reply, receiver) = oneshot::channel();
    let exchange = Exchange {
        operation: close_operation(transfer),
        reply,
    };
    // The session skips an exchange whose reply nobody holds, so the reply is awaited.
    if requests.send_timeout(exchange, REQUEST_TIMEOUT).await.is_ok() {
        let _ = receiver.await;
    }
}
