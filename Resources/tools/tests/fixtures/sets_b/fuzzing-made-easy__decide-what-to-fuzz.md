2026-08-04 • 39 minute read

# Fuzzing Made Easy #5: How to decide what to fuzz in a complex target

![Photo of Marc Heuse](https://srlabs.de/img/assets/authors/srl_headshot_marc_heuse-320.c5b3b05101.avif)

[Marc Heuse @marcheuse](https://www.linkedin.com/in/marcheuse/)

### Key takeaways

- **It's about what to fuzz first, not what to fuzz.** On a large target almost everything untrusted input can reach should be fuzzed eventually. The skill is deciding the order.
- **Start from a trust model.** Decide what counts as untrusted input before you rank anything. Functions that never see untrusted input drop out on their own.
- **Follow the data.** The path from an entry point to a dangerous operation tells you what to fuzz, where to set the scope, and what to mock.
- **Reachable is not the same as fuzzed.** Code behind a handshake, a verifier, or a decryption step may need a focused harness or a realistic peer model, or the fuzzer never exercises it deeply.
- **Go big, and stay realistic.** Use at least one large harness that drives the target end-to-end from input it could really receive, then add focused harnesses where filters suppress depth or stronger oracles are available. Check the portfolio with static reachability and hand off to harness writing (#2) and coverage analysis (#8).

## Introduction

The other posts in this series assume you already have a target and know which function to fuzz. [Fuzzing Made Easy #1](https://srlabs.de/blog/guide-to-writing-fuzzing-harness) and [#2](https://srlabs.de/blog/unlocking-secrets-effective-fuzzing-harness) cover how to write a good harness, and [#8](https://srlabs.de/blog/coverage-analysis) covers how to measure what your campaign reached. This post steps back to the question that comes before all of that: someone hands you a large, unfamiliar codebase - where do you even start?

On a small library the answer is obvious. A base64 decoder or a standalone XML parser has one thing to fuzz, and you fuzz it. A real target is the opposite problem. It has many subsystems, dozens or hundreds of public functions, several ways for input to get in, and you cannot fuzz all of it at once with the time and machines you have. "What do I fuzz?" has no single answer, and getting the order wrong wastes weeks of CPU and your own time.

This article walks through analysis end to end: define what counts as untrusted, map everything untrusted input can reach, follow the data to where it gets dangerous, rank it, and then shape each harness - its entry point, the checks it has to get past, its statefulness, and the invariants that catch silent bugs. We use [Mbed TLS](https://github.com/Mbed-TLS/mbedtls) as a running example so you can follow along on a real, complex target. At the end we show how AI can do some of this legwork for you, and how the result hands straight back to harness writing and coverage analysis.

> All Mbed TLS references are against the **4.1.0 LTS** release (which was the current version when we began writing this blog post. File and line numbers move between versions, so check them against your own checkout. The sub-project *tf-psa-crypto* is not analyzed as a separate target here, although the end-to-end builds still link code from it.

To checkout the version this blog post is based on to easily follow along (commit 0fe989b6b514192783c469039edd325fd0989806):

``` bash
git clone -b v4.1.0 https://github.com/Mbed-TLS/mbedtls
cd mbedtls
git submodule init
git submodule update --recursive
```

## On a big target, the question is not what to fuzz, but what to fuzz first

Small targets have one obvious thing to fuzz. Big targets have the opposite trouble: too many things, and no way to cover them all at once. The instinct is to ask "what should I fuzz?" - but that framing is wrong, and it leads people to fuzz one thing and call it done. Other people are overwhelmed and do not even know where to start.

![How to eat an elephant? Bite by bite.](https://srlabs.de/img/content/blog/post-assets/decide-what-to-fuzz/elephant-1448.3863eaa245.avif)

Figure 1: How to eat an elephant

- how close is the attacker (remote beats local-cross-process, which in turn, beats local))
- whether they're authenticated in a meaningful way
- any other privilege boundary they cross

Write down where the input comes from and what shape it has (raw bytes, a file, a struct).

**On Mbed TLS →** Let's have a look at the certificate path. A peer's certificate arrives as DER bytes and flows: `mbedtls_x509_crt_parse` (x509_crt.c:1392) → `mbedtls_x509_crt_parse_der` (x509_crt.c:1381) → the real walker `x509_crt_parse_der_core` (x509_crt.c:1072), which first validates the outer DER `SEQUENCE` against the supplied buffer and then allocates and copies the certificate-sized slice:

``` text
  /* library/x509_crt.c:1113 - the outer SEQUENCE length has been checked */
  crt->raw.len = (size_t) (crt_end - buf);
  if (make_copy != 0) {
      crt->raw.p = p = mbedtls_calloc(1, crt->raw.len);   /* :1116 - checked, attacker-controlled length */
      ...
      memcpy(crt->raw.p, buf, crt->raw.len);              /* :1121 - bounded copy of that certificate slice */
```

- **Round-trip.** Mbed TLS ships a genuine inverse pair: `mbedtls_ssl_session_load` (`ssl_tls.c:4116`) and `mbedtls_ssl_session_save` (`ssl_tls.c:4039`) (likewise `context_load`/`context_save` at `:5131`/`:4667`). Load a fuzzed blob: if it loads, save it, load the saved form again, and assert that the two generated serializations are byte-identical. That is a save→load→save idempotence check over a real binary parser, and no shipped harness in the 4.1.0 tree performs it. Remember that it tests the trusted-internal-state threat model described earlier.
- **Differential.** Parse and verify a certificate with both Mbed TLS (`mbedtls_x509_crt_parse` → `mbedtls_x509_crt_verify`) and a second stack such as OpenSSL, align whole-input consumption and verification settings, and save disagreements for triage. A mismatch may expose the wrong-answer class a crash-only harness would miss, but it is not automatically a defect.
- **Consistency across fan-out.** A parsed certificate feeds many accessors: `mbedtls_x509_crt_info`, `check_key_usage`, `has_ext_type`, `is_revoked`. The shipped harness exercises only the first; contract-based assertions across the others can turn inconsistent behavior into a reported failure.

Putting the pieces together, the first-pass order for this build and threat model is:

| Rank | Surface / harness | Exposure | Why now | Gap / action |
|----|----|----|----|----|
| 1 | X.509, CRL and PKCS#7 parser portfolio | remote peer or untrusted file, depending on the caller | nested DER, extensions and semantic decisions before signature verification | retain the parser harnesses; improve seeds and add invariants and differential triage |
| 2 | full TLS/DTLS server handshake | remote, unauthenticated peer | broad state and cross-stage interaction coverage | fix the static-certificate lifecycle and add a valid-peer path to protected stages |
| 3 | raw DTLS records and TLS 1.3 early data | remote, pre-authentication | exposed record paths missing from the shipped harness set | add focused roots at `mbedtls_ssl_check_record` and `mbedtls_ssl_read_early_data` |
| 4 | certificate verification and downstream consumers | remote peer or untrusted file, depending on the caller | trust decisions and wrong-answer bugs need stronger oracles | call verification and accessors explicitly with aligned policy inputs |
| 5 | serialized session and context loaders | corrupted trusted cache, application misuse, or compromised protection boundary | complex binary state with a distinct, valuable robustness model | add direct load/save idempotence harnesses and label the attacker model |

**On Mbed TLS →** The [`fuzz-reachability`](https://github.com/AFLplusplus/fuzz-reachability) tool, introduced in [#8](https://srlabs.de/blog/coverage-analysis), does this for C/C++/Rust/Ziggy harnesses. Run it per harness root and union the results:

``` bash
# one run per harness root (build the harnesses first, e.g. with gllvm), then union the reached sets
reachability run --lang c --project . \
  --artifact build/programs/fuzz/fuzz_server --entry LLVMFuzzerTestOneInput
```

**On Mbed TLS →** We built an AI skill that runs exactly this pipeline. On Mbed TLS it produces a ranked plan: certificate and ASN.1 parsing high, the handshake state machine high but costlier to harness, getters and configuration dropped, with each line carrying its evidence:

| Rank | Harness | Root | Exposure | Severity / rationale | Gap |
|----|----|----|----|----|----|
| 1 | H-01 | `mbedtls_x509_crt_parse` | remote or local | high (nested DER/extension parsing) | existing crash-only harness; oracle gap |
| 2 | H-02 | full handshake (fuzz_server) | remote, unauth | high (state / logic) | dynamic depth gap |
| 3 | H-03 | cert differential (OpenSSL) | remote or local | high-value semantic discrepancies | new oracle |

## Further reading

- [Mbed TLS](https://github.com/Mbed-TLS/mbedtls) - the library used as the running example; its harnesses live in `programs/fuzz/`
- [AFLplusplus/fuzz-reachability](https://github.com/AFLplusplus/fuzz-reachability) - static reachability for C/C++/Rust fuzz harnesses: which functions a root can reach, with the residual broken out
- [AFLplusplus/cov-analysis](https://github.com/AFLplusplus/cov-analysis) - dynamic coverage reports and diffs, the companion to static reachability ([#8](https://srlabs.de/blog/coverage-analysis))

------------------------------------------------------------------------

## What We’ve Covered and What’s Ahead

Missed an article? Here’s the list:

✅ #0: [Fuzzing Made Easy: Outline](https://srlabs.de/blog/fuzzing-made-easy-outline)

✅ #1: [How to write a harness](https://srlabs.de/blog/guide-to-writing-fuzzing-harness)

✅ #2: [Unlocking the secrets of effective fuzzing harnesses](https://srlabs.de/blog/unlocking-secrets-effective-fuzzing-harness)

#### Special Fuzzing Targets

✅ #1: [Fuzzing CosmWasm Smart Contracts](https://srlabs.de/blog/cosmwasm)
