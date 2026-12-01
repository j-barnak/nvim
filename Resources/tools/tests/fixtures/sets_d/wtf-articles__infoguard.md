This blog post is part of a series analyzing the attack surface for Endpoint Detection and Response (EDR) solutions by [p0w1_](https://x.com/p0w1_). Parts 1-3 are linked, with concluding notes for that initial sub-series in Part 3.

- [Part 1](https://labs.infoguard.ch/posts/edr_part1_intro_-_security_analysis_of_edr_drivers/) gives an overview of the attack surface of EDR software and describes the process for analysing drivers from the perspective of a low-privileged user.
- [Part 2](https://labs.infoguard.ch/posts/edr_part2_driver_analysis_results/) describes the results of the EDR driver security analysis. A minor authentication issue in the Windows driver of the Cortex XDR agent was identified (CVE-2024-5905). Additionally a PPL-”bypass” as well as a detection bypass by early startup. Furthermore, snapshot fuzzing was applied to a Mini-Filter Communication Port of the Sophos Intercept X Windows Mini-Filter driver.
- [Part 3](https://labs.infoguard.ch/posts/edr_part3_one_bug_to_stop_them_all/) describes a DoS vulnerability affecting most Windows EDR agents. This vulnerability allows a low-privileged user to crash/stop the agent permanently by exploiting an issue in how the agent handles preexisting objects in the Object Manager’s namespace. Only some vendors assigned a CVE (CVE-2023-3280, CVE-2024-5909, CVE-2024-20671).
- [Part 4](https://labs.infoguard.ch/posts/attacking_edr_part4_fuzzing_defender_scanning_and_emulation_engine) (**this post**) describes the fuzzing process of Microsoft Defender’s scanning and emulation engine `mpengine.dll`. Multiple out-of-bounds read and null dereference bugs were identified by using Snapshot Fuzzing with WTF and kAFL/NYX. These bugs can be used to crash the main Defender process as soon as the file is scanned. None of the bugs appear to be exploitable for code execution.

# 1. Introduction

Microsoft Defender (and Defender for Endpoint) is a very interesting target for attackers. It’s installed by default, runs as SYSTEM, has 1-click remote attack surface and has a vast codebase that parses and unpacks numerous file formats, making it prone to memory corruption vulnerabilities. Despite this, it does not receive much attention from public vulnerability researchers.

Tavis Ormandy from Google Project Zero was one of the first to look into it and find an exploitable vulnerability [CVE-2017-8558](https://project-zero.issues.chromium.org/issues/42450309). He created a DLL loader on Linux to fuzz it called [loadlibrary](https://github.com/taviso/loadlibrary) because at that time, no suitable Windows fuzzer for this target was available. Another RCE is [CVE-2021-34522](https://msrc.microsoft.com/update-guide/vulnerability/CVE-2021-34522). Afterwards, relatively little research or vulnerabilities were published, which motivated me to explore this target.

# 2. Summary

Microsoft Defender and Defender for Endpoint include a local analysis engine `mpengine.dll`, to identify potentially malicious files. This engine performs static checks and uses emulation environments for different file types. This target was fuzzed on Windows mainly using the snapshot fuzzer [WTF](https://github.com/0vercl0k/wtf). Additionally, [kAFL/NYX](https://github.com/IntelLabs/kAFL) and [Jackalope](https://github.com/googleprojectzero/Jackalope) were tested. WTF found nine different bugs (OOB-reads and null dereferences), some of which can be used to crash Defender(`MsMpEng.exe`) under normal conditions. Some bugs only lead to a crash with PageHeap enabled. However, after my analysis, none of the bugs appear to be exploitable for code execution. Therefore, these bugs can primarily be used to kill Defender, allowing subsequent malicious actions without detection or prevention. For example, a malicious file could be delivered alongside an initial access payload to kill Defender before the payload executes. Alternatively, it could be used in an internal network to disable Defender by uploading the file to a target host or share before dumping credentials.

Microsoft officially doesn’t care about these vulnerabilities and responds with the famous:

> After careful investigation, this case has been assessed as moderate severity and does not meet MSRC’s bar for immediate servicing.

Despite this, they have probably quietly fixed at least one reported bug within a few weeks.

**Update:** Shortly after this post was published, all bugs were fixed silently.

# 3. How to fuzz `mpengine.dll`?

In 2017, Google Project Zero fuzzed it on Linux by creating a [DLL loader](https://github.com/taviso/loadlibrary) and writing this [harness](https://github.com/taviso/loadlibrary/blob/master/mpclient.c). The original harness does no longer work on newer mpengine versions but this could be fixed by some changes. In 2022, [S2W](https://medium.com/s2wblog/fuzzing-the-shield-cve-2022-24548-96f568980c0) ported the harness to a newer mpengine version (though not publicly released) and fuzzed it using Jackalope.

Both approaches manually booted mpengine using `RSIG_BOOTENGINE` and then initiated a scan by `RSIG_SCAN_STREAMBUFFER`:

``` cpp
BootParams.ClientVersion = BOOTENGINE_PARAMS_VERSION;
BootParams.Attributes    = BOOT_ATTR_NORMAL;
BootParams.SignatureLocation = L"engine";
BootParams.ProductName = L"Legitimate Antivirus";
EngineConfig.QuarantineLocation = L"quarantine";
EngineConfig.Inclusions = L"*.*";
EngineConfig.EngineFlags = 1 << 1;
BootParams.EngineInfo = &EngineInfo;
BootParams.EngineConfig = &EngineConfig;
KernelHandle = NULL;
__rsignal(&KernelHandle, RSIG_BOOTENGINE, &BootParams, sizeof BootParams) != 0

[...]

ScanParams.Descriptor        = &ScanDescriptor;
ScanParams.ScanReply         = &ScanReply;
ScanReply.EngineScanCallback = EngineScanCallback;
ScanReply.field_C            = 0x7fffffff;
ScanDescriptor.Read          = ReadStream;  //The fuzzing payload is read by this function
ScanDescriptor.GetSize       = GetStreamSize;
ScanDescriptor.GetName       = GetStreamName;
__rsignal(&KernelHandle, RSIG_SCAN_STREAMBUFFER, &ScanParams, sizeof ScanParams)
```

The question for me was: does this actually scan the content in the exact same way as when a file or stream is scanned under normal operating conditions? Perhaps there are other configurations, or it scans files differently than streams?

While browsing `mpengine.dll` in IDA, I noticed many configuration options that could influence fuzzing results if they differed from a real environment: ![](https://labs.infoguard.ch/_astro/mpengine_queryconfig.BF6E4thy_1oRguY.webp)

# 4. Fuzzing

## 4.6 Fuzzing with Jackalope

As I already had a harness to trigger a scan using `RSIG_SCAN_STREAMBUFFER` from the kAFL harness, I wanted to test Jackalope as I hadn’t used it before. However, Jackalope proved less suitable for this target because the initialization (loading `mpengine.dll`) is time-consuming, taking about 10 seconds per launch.

The code of the harness based on mpclient.c is on Github: [jackalope_defender_harness_stream.c](https://github.com/ig-labs/Defender-mpengine-Fuzzing/blob/main/jackalope_defender_harness_stream.c)

Initially, the initialization happened for every single run because Jackalope restarts on new coverage even if you use persistent fuzzing. Therefore, `-clean_target_on_coverage 0` is necessary.

However, the target still needed to reload frequently due to timeouts with some inputs. If the timeout was set low, the target reloaded frequently. If set high, it spent too much time on slow inputs. Additionally, many crashing files were already in the seeds, causing further reloads. Ultimately, it was too slow, making a snapshot fuzzer the better choice for mpengine.

``` powershell
PS C:\fuzzing\Jackalope\build\Release> .\fuzzer.exe -crash_retry 0 -generate_unwind -coverage_retry 0 -clean_target_on_coverage 0 -in seeds -out out -t1 100000 -t 10000 -delivery shmem -instrument_module mpengine.dll -target_module jackalope_defender_harness_stream.exe -target_method scanFile -nargs 0 -iterations 1000 -persist -loop -nthreads 1 -- jackalope_defender_harness_stream.exe "@@"
Fuzzer version 1.00
156019 input files read
Running input sample seeds\000132616d55e4bd0866cb5ed828dc88
setup shared mem shm_fuzz_31364_1
[+] Starting... jackalope_defender_harness_stream.exe
[+++++++] NEW START!
laoded dll
got rsignal addr 5fc0e2e0
size BootParams: 1b8

Total execs: 1
Unique samples: 0 (0 discarded)
Crashes: 0 (0 unique)
Hangs: 0
Offsets: 0
Execs/s: 1

Total execs: 1
Unique samples: 0 (0 discarded)
Crashes: 0 (0 unique)
Hangs: 0
Offsets: 0
Execs/s: 0
```

# 5. Results

Here is a list of the identified bugs (note: `mpengine.dll` base address was `0x7ffcdbab0000`):

### crash2-EXCEPTION_ACCESS_VIOLATION_READ-0x7ffcdbba5fdf

Null Pointer Dereference. Reliably crashes Defender.

File type: `unknown`

``` plaintext
mpengine!FilteredTrie<unsigned long,FilteredTrieSerializer<unsigned long>,1>::match+0x603
mpengine!hstr_internal_search_worker+0x108
mpengine!hstr_internal_search+0x7e
mpengine!DmgScanner::Scan+0x682
mpengine!dmg_scanfile+0x63
mpengine!UfsScannerWrapper::ScanFile+0x9f
```

![](https://labs.infoguard.ch/_astro/crash2_windbg.DiGuj8Tt_G7T8u.webp)

## 5.1 Example POCs

Crash Defender by clicking a link that triggers a “PDF” download. This could be used in combination with an initial access payload: ![](https://labs.infoguard.ch/_astro/crash2_web_link.CSfog9Dm_1jJ0DT.webp)

Crash Defender by uploading a file via SMB before dumping credentials: ![](https://labs.infoguard.ch/_astro/Defender_crash2_samdump1.BC5A9hPV_Za4zQ1.webp)

# 6. Conclusion

The initial assumption that `mpengine.dll` is an interesting fuzzing target proved correct. Nine memory-related bugs were identified that led to a denial of service. While this specific research did not uncover RCEs, the methodology could have potentially revealed exploitable bugs. Nevertheless, attackers can leverage such denial-of-service vulnerabilities to crash Defender before executing subsequent malicious actions (see [5.1 Example POCs](#51-example-pocs)).

Depending on the specific scenario, some of the identified crashes have a CVSS v4.0 score of approximately 6.8/10 (e.g., `CVSS:4.0/AV:L/AC:L/AT:N/PR:N/UI:P/VC:N/VI:N/VA:H/SC:N/SI:N/SA:N` for a downloaded file). However, for some mail clients, Defender can also be configured to scan files automatically which would lead to a remote attack without user interaction.

Given that these vulnerabilities can be easily exploited to repeatedly crash Defender’s main process, we believe these issues warrant addressing by Microsoft. During our tests, no corresponding alerts were observed in the security dashboard following these crashes or subsequent malicious actions.
