### Changed

- The server uses tokio-tungstenite 0.30, which refuses a connector WebSocket upgrade whose `Sec-WebSocket-Key` is malformed.
- Connector bindings are generated with typify 0.10. The wire format does not change.
