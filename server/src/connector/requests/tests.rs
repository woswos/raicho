use raicho_protocol::contract_generated::{Operation, Outcome};
use serde_json::json;
use tokio::sync::oneshot;

use super::{Awaited, queue};

fn message(body: bool) -> Outcome {
    let mut result = json!({
        "kind": "message",
        "subject": "Quarterly notes",
        "author": "Reader <reader@raicho.test>",
        "to": [],
        "cc": [],
        "recipients_truncated": false,
        "date": "2026-12-01T09:30:00Z",
        "html": "none",
        "attachments": [],
        "attachments_truncated": false,
        "notices": []
    });
    if body {
        result["body"] = json!({ "transfer": "BBBBBBBBBBBBBBBBBBBBBB", "size": 2 });
    }
    serde_json::from_value(result).unwrap()
}

#[tokio::test]
async fn a_reply_dropped_before_it_was_read_closes_its_transfer() {
    let (requests, mut exchanges) = queue();
    let (reply, receiver) = oneshot::channel();
    assert!(reply.send(Ok(message(true))).is_ok());
    drop(Awaited::new(receiver, requests));
    let exchange = exchanges.recv().await.unwrap();
    assert!(
        matches!(&exchange.operation, Operation::CloseTransfer(close) if close.transfer.as_str() == "BBBBBBBBBBBBBBBBBBBBBB")
    );
}

#[tokio::test]
async fn a_read_reply_or_one_without_a_body_closes_nothing() {
    let (requests, mut exchanges) = queue();
    let (reply, receiver) = oneshot::channel();
    assert!(reply.send(Ok(message(true))).is_ok());
    let mut awaited = Awaited::new(receiver, requests.clone());
    assert!(awaited.receiver().await.is_ok());
    drop(awaited);
    let (reply, receiver) = oneshot::channel();
    assert!(reply.send(Ok(message(false))).is_ok());
    drop(Awaited::new(receiver, requests));
    tokio::task::yield_now().await;
    assert!(exchanges.try_recv().is_err());
}
