### Changed

- The connector protocol is now version 3. It adds the frames for reading a
  message and pulling its body in chunks, which later releases use. The server and
  Thunderbird images must be upgraded together, because a version 2 connector
  cannot authenticate to a version 3 server.
