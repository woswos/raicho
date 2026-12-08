use raicho_protocol::contract_generated::Outcome;
use tokio::sync::{mpsc, oneshot};

use super::{Exchange, RequestFailure, opened_transfer, send_close};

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
        // After close, a reply sent late fails back to the session, which closes its transfer itself.
        self.receiver.close();
        let Ok(Ok(outcome)) = self.receiver.try_recv() else {
            return;
        };
        let Some(transfer) = opened_transfer(outcome) else {
            return;
        };
        tokio::spawn(send_close(self.requests.clone(), transfer));
    }
}
