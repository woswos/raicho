### Security

- Update serde_json to 1.0.157. It fixes skipped JSON validation when
  deserializing `RawValue` from a map (RUSTSEC-2026-0649) and a stack overflow
  when parsing untrusted input (RUSTSEC-2026-0650).
- Update url to 2.5.9 under SQLx. It fixes a stack overflow in `Url::origin()`
  on nested `blob:` URLs (RUSTSEC-2026-0592).
- Update cross-spawn to 7.1.2 under ESLint. It fixes command and argument
  injection on Windows (GHSA-ghv9-86vm-4v8m, GHSA-m6qr-m48x-3xhh,
  GHSA-w3gc-668g-rf8f).
- Drop the minimatch override, because ESLint and typescript-eslint now accept
  minimatch 11. The lock moves to 11.0.11, which fixes `escape()` output,
  quadratic wildcard compile time, and pattern cache growth
  (GHSA-c859-jr93-m5j4, GHSA-cf2h-pxjq-68xw, GHSA-hqmv-qgp3-jx75).
