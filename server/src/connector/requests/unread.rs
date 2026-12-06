use raicho_protocol::contract_generated::Outcome;
use tokio::sync::{mpsc, oneshot};

use super::{Exchange, RequestFailure, close_operation, opened_transfer};

type Receiver = oneshot::Receiver<Result<Outcome, RequestFailure>>;

/// A reply receiver that closes the transfer of a reply its caller dropped before reading it.
pub(super) struct Awaited {
    receiver: Receiver,
    requests: mpsc::Sender<Exchange>,
}

impl Awaited {
    pub fn new(receiver: Receiver, requests: mpsc::Sender<Exchange>) -> Self {
        Self { receiver, requests }
    }

    pub fn receiver(&mut self) -> &mut Receiver {
        &mut self.receiver
    }
}

impl Drop for Awaited {
    fn drop(&mut self) {
        let Ok(Ok(outcome)) = self.receiver.try_recv() else {
            return;
        };
        let Some(transfer) = opened_transfer(outcome) else {
            return;
        };
        let requests = self.requests.clone();
        tokio::spawn(async move {
            let (reply, receiver) = oneshot::channel();
            let exchange = Exchange {
                operation: close_operation(transfer),
                reply,
            };
            if requests.send(exchange).await.is_ok() {
                let _ = receiver.await;
            }
        });
    }
}
