use axum::http::{Method, StatusCode};
use serde_json::json;

use crate::support::browser::Browser;
use crate::support::mock_backend::{MESSAGE_TEXT, READABLE};

#[tokio::test]
async fn the_message_route_returns_headers_text_and_attachments_without_caching() {
    let browser = Browser::new().await;
    let session = browser.sign_in().await;
    let response = browser.get(&format!("/api/mail/messages/{READABLE}"), &session).await;
    assert_eq!(response.status, StatusCode::OK);
    assert_eq!(response.body["text"], MESSAGE_TEXT);
    assert_eq!(response.body["html"], "available");
    assert_eq!(response.body["notices"], json!(["body_truncated"]));
    assert_eq!(response.body["attachments"][0]["id"], "mock.attachment-1");
    assert_eq!(response.headers["cache-control"], "no-store");
    assert_eq!(response.headers["referrer-policy"], "no-referrer");
    browser.finish().await;
}

#[tokio::test]
async fn message_failures_keep_their_categories_and_head_starts_no_read() {
    let browser = Browser::new().await;
    let session = browser.sign_in().await;
    let stale = browser.get("/api/mail/messages/mock.message-2", &session).await;
    assert_eq!(stale.body, json!({"error": "stale_handle"}));
    let invalid = browser.get("/api/mail/messages/bad%20handle", &session).await;
    assert_eq!(invalid.body, json!({"error": "invalid_request"}));
    let reads = browser.backend.reads();
    let head = browser
        .send(
            Method::HEAD,
            &format!("/api/mail/messages/{READABLE}"),
            Some(&session),
            None,
        )
        .await;
    assert_eq!(head.status, StatusCode::METHOD_NOT_ALLOWED);
    assert_eq!(head.headers["allow"], "GET");
    assert_eq!(browser.backend.reads(), reads);
    browser.finish().await;
}
