### Changed

- The connector protocol is now version 4. It adds the `html` body kind to `read_message`, which a later release uses to show formatted mail. The server and Thunderbird images must be upgraded together, because a version 3 connector cannot authenticate to a version 4 server.
