### Changed

- The server uses tokio-tungstenite 0.30, which refuses a connector WebSocket upgrade whose `Sec-WebSocket-Key` is malformed.
