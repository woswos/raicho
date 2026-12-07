use std::sync::Arc;
use std::time::Duration;

use raicho_protocol::limits_generated::{MAXIMUM_BODY_PART_BYTES, MAXIMUM_PENDING_REQUESTS, REQUEST_TIMEOUT_MS};
use raicho_server::mail::{ConnectorBackend, HtmlState, MailBackend, MailFailure, Message, Notice};
use serde_json::{Value, json};
use tokio::task::JoinHandle;

use crate::mail_connector_backend::{Connection, handle};
use crate::support::{Fixture, elapse};

fn message(body: Option<usize>) -> Value {
    let mut result = json!({"kind":"message","subject":"Quarterly notes","author":"Zoë <zoe@raicho.test>",
        "to":["Reader <reader@raicho.test>"],"cc":[],"recipients_truncated":false,
        "date":"2026-12-01T09:30:00Z","html":"available",
        "attachments":[{"id":handle('P'),"name":"notes.txt","content_type":"text/plain","size":42}],
        "attachments_truncated":true,"notices":["body_truncated"]});
    if let Some(size) = body {
        result["body"] = json!({"transfer":handle('T'),"size":size});
    }
    result
}

fn chunk(offset: usize, data: &str, last: bool) -> Value {
    json!({"kind":"chunk","offset":offset,"data":data,"last":last})
}

fn read(backend: &Arc<ConnectorBackend>, message: String) -> JoinHandle<Result<Message, MailFailure>> {
    let backend = Arc::clone(backend);
    tokio::spawn(async move { backend.read_message(&message).await })
}

async fn opened() -> (Fixture, Arc<ConnectorBackend>, Connection, String) {
    let fixture = Fixture::new().await;
    let backend = Arc::new(ConnectorBackend::new(Arc::clone(&fixture.connector)));
    let connection = Connection::open(&fixture).await;
    let message = format!("{}.{}", connection.generation, handle('M'));
    (fixture, backend, connection, message)
}

async fn closed(connection: &mut Connection) {
    let request = connection.request().await;
    assert_eq!(
        request["operation"],
        json!({"name":"close_transfer","transfer":handle('T')})
    );
}

#[tokio::test]
async fn the_body_is_pulled_chunk_by_chunk_and_joined_across_a_split_code_point() {
    let (fixture, backend, mut connection, message_handle) = opened().await;
    let reading = read(&backend, message_handle.clone());
    let request = connection.answer(message(Some(7))).await;
    assert_eq!(
        request,
        json!({"name":"read_message","message":handle('M'),"body":"plain"})
    );
    // "Hä!" plus "\nok" split inside the two bytes of "ä".
    assert_eq!(
        connection.answer(chunk(0, "SMM=", false)).await,
        json!({"name":"read_transfer","transfer":handle('T'),"offset":0})
    );
    assert_eq!(
        connection.answer(chunk(2, "pCEKb2s=", true)).await,
        json!({"name":"read_transfer","transfer":handle('T'),"offset":2})
    );
    let read = reading.await.unwrap().ok().unwrap();
    assert_eq!(read.text.as_deref(), Some("Hä!\nok"));
    assert_eq!(read.to, ["Reader <reader@raicho.test>"]);
    assert_eq!(read.html, HtmlState::Available);
    assert_eq!(read.notices, [Notice::BodyTruncated]);
    assert!(read.attachments_truncated);
    assert_eq!(
        read.attachments[0].id,
        format!("{}.{}", connection.generation, handle('P'))
    );
    fixture.finish().await;
}

#[tokio::test]
async fn a_message_without_a_body_needs_no_transfer() {
    let (fixture, backend, mut connection, message_handle) = opened().await;
    let reading = read(&backend, message_handle);
    connection.answer(message(None)).await;
    assert!(reading.await.unwrap().ok().unwrap().text.is_none());
    fixture.finish().await;
}

#[tokio::test]
async fn bad_chunks_fail_the_read_and_close_the_transfer() {
    let invalid_utf8 = [chunk(0, "/w==", true)];
    let wrong_offset = [chunk(1, "SA==", true)];
    let past_size = [chunk(0, "SGVsbG8h", false)];
    let short = [chunk(0, "SA==", true)];
    let stalled = [chunk(0, "", false)];
    for (size, chunks) in [
        (1, &invalid_utf8[..]),
        (1, &wrong_offset[..]),
        (2, &past_size[..]),
        (2, &short[..]),
        (1, &stalled[..]),
    ] {
        let (fixture, backend, mut connection, message_handle) = opened().await;
        let reading = read(&backend, message_handle);
        connection.answer(message(Some(size))).await;
        for answer in chunks {
            connection.answer(answer.clone()).await;
        }
        assert!(matches!(reading.await.unwrap(), Err(MailFailure::BackendFailed)));
        closed(&mut connection).await;
        fixture.finish().await;
    }
}

#[tokio::test]
async fn a_body_over_the_part_limit_is_refused_before_any_pull() {
    let (fixture, backend, mut connection, message_handle) = opened().await;
    let reading = read(&backend, message_handle);
    connection.answer(message(Some(MAXIMUM_BODY_PART_BYTES + 1))).await;
    assert!(matches!(reading.await.unwrap(), Err(MailFailure::BackendFailed)));
    closed(&mut connection).await;
    fixture.finish().await;
}

#[tokio::test]
async fn a_dropped_read_closes_its_transfer() {
    let (fixture, backend, mut connection, message_handle) = opened().await;
    let reading = read(&backend, message_handle);
    connection.answer(message(Some(2))).await;
    connection.request().await;
    reading.abort();
    closed(&mut connection).await;
    fixture.finish().await;
}

#[tokio::test]
async fn a_reply_nobody_awaits_closes_the_transfer_it_carries() {
    let (fixture, backend, mut connection, message_handle) = opened().await;
    let reading = read(&backend, message_handle);
    let request = connection.request().await;
    reading.abort();
    let _ = reading.await;
    connection.reply(&request, message(Some(2))).await;
    closed(&mut connection).await;
    fixture.finish().await;
}

#[tokio::test]
async fn a_read_dropped_while_the_request_queue_is_full_still_closes_its_transfer() {
    let (fixture, backend, mut connection, message_handle) = opened().await;
    let reading = read(&backend, message_handle);
    connection.answer(message(Some(2))).await;
    let accounts = || {
        let backend = Arc::clone(&backend);
        tokio::spawn(async move { backend.accounts().await })
    };
    // The first batch fills the pending replies, so the second one stays in the queue.
    let mut others: Vec<_> = (1..MAXIMUM_PENDING_REQUESTS).map(|_| accounts()).collect();
    tokio::time::sleep(Duration::from_millis(50)).await;
    others.extend((0..MAXIMUM_PENDING_REQUESTS).map(|_| accounts()));
    tokio::time::sleep(Duration::from_millis(50)).await;
    reading.abort();
    let _ = reading.await;
    let mut closed = false;
    // The close waits behind every queued request, so it is the last frame.
    for _ in 0..=2 * MAXIMUM_PENDING_REQUESTS {
        let request = connection.request().await;
        if request["operation"]["name"] == "close_transfer" {
            assert_eq!(request["operation"]["transfer"], handle('T'));
            closed = true;
            break;
        }
        connection
            .reply(&request, json!({"kind":"accounts","accounts":[]}))
            .await;
    }
    assert!(closed);
    for other in others {
        assert!(other.await.unwrap().is_ok());
    }
    fixture.finish().await;
}

#[tokio::test]
async fn a_read_ends_when_its_whole_deadline_passes_although_each_chunk_answered_in_time() {
    let (fixture, backend, mut connection, message_handle) = opened().await;
    let reading = read(&backend, message_handle);
    connection.answer(message(Some(2))).await;
    elapse(REQUEST_TIMEOUT_MS / 2 + 100).await;
    connection.answer(chunk(0, "SA==", false)).await;
    elapse(REQUEST_TIMEOUT_MS / 2 + 100).await;
    let finished = tokio::time::timeout(Duration::from_secs(1), reading).await;
    assert!(matches!(finished, Ok(Ok(Err(MailFailure::BackendTimeout)))));
    loop {
        let request = connection.request().await;
        if request["type"] == "request" && request["operation"]["name"] == "close_transfer" {
            break;
        }
    }
    fixture.finish().await;
}
