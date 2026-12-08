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

#[tokio::test]
async fn a_late_reply_keeps_the_session_when_the_outbox_has_no_room_for_its_close() {
    use raicho_protocol::channel::{Channel, Peer};
    use raicho_protocol::contract_generated::{Generation, Reply};

    use super::super::outbox::{OUTBOX_FRAMES, channel};
    use super::super::wire;
    use super::Requests;

    let generation: Generation = "0123456789abcdef0123456789abcdef".parse().unwrap();
    let mut sealing = Channel::new([7; 32], Peer::Server);
    // The writer is never driven, so every sealed frame stays queued.
    let (outbox, _outgoing) = channel(futures_util::sink::drain::<tokio_tungstenite::tungstenite::Message>());
    let mut requests = Requests::new();
    let (requests_sender, mut exchanges) = queue();
    let (reply, receiver) = oneshot::channel();
    requests_sender
        .try_send(super::Exchange {
            operation: super::close_operation("CCCCCCCCCCCCCCCCCCCCCC".parse().unwrap()),
            reply,
        })
        .unwrap();
    assert!(
        requests
            .send(&outbox, &generation, &mut sealing, exchanges.try_recv().unwrap())
            .is_ok()
    );
    drop(receiver);
    for sequence in 2..=OUTBOX_FRAMES as u64 {
        assert!(outbox.reserve().is_ok_and(|slot| {
            slot.send(wire::ping(&generation, sequence, &mut sealing));
            true
        }));
    }
    let late: Reply = serde_json::from_value(json!({
        "type": "reply",
        "protocol_version": 3,
        "generation": generation.as_str(),
        "request_id": 1,
        "mac": "0".repeat(64),
        "result": serde_json::to_value(message(true)).unwrap(),
    }))
    .unwrap();
    assert!(requests.complete(&outbox, &generation, &mut sealing, late).is_ok());
}
