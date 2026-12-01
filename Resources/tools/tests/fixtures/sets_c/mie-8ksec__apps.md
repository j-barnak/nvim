## Introduction

In [Part 1](https://www.8ksec.io/mie-deep-dive-kernel/), we explored the fundamentals of Memory Integrity Enforcement (MIE), how it works at the hardware level, and how to analyze the kernel implementation using Binary Ninja. Now in Part 2, we’ll shift to the practical side:

- How to enable MIE in your own applications
- How to check if an app has MIE enabled via entitlements
- Analyzing the MIE demo app code
- Understanding and analyzing MIE crash logs

By the end of this post, you’ll be able to verify MIE protection in any iOS application and understand what happens when MIE catches a memory corruption bug.

------------------------------------------------------------------------

### Enabling MIE in Xcode

To enable MIE for your application:

1.  **Open your project in Xcode**

2.  **Navigate to Signing & Capabilities**

    - Select your target
    - Go to “Signing & Capabilities” tab

3.  **Add Enhanced Security**

    - Click the **”+”** button to add a capability
    - Search for and select **“Enhanced Security”**

4.  **Enable Hardware Memory Tagging**

    - Check the box for **“Hardware Memory Tagging”**

The key entitlement for MIE is:

``` xml
<key>com.apple.security.cs.checked_allocations</key>
<true/>
```

Let’s examine three versions of the same app with different configurations:

#### App 1: No Enhanced Security

``` bash
$ codesign -d --entitlements - MIEDemo_NoEnhancedSecurity.app/MIEDemo

Executable=/path/to/MIEDemo_NoEnhancedSecurity.app/MIEDemo
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" ...>
<plist version="1.0">
<dict>
    <key>application-identifier</key>
    <string>TEAMID.com.8ksec.MIEDemo</string>
    <!-- No MIE-related entitlements -->
</dict>
</plist>
```

### Key Fields to Examine

#### 1. Exception Type and Flavor

``` json
"exception": {
  "type": "EXC_GUARD",
  "flavors": ["GUARD_EXC_MTE_SYNC_FAULT"]
}
```

**`GUARD_EXC_MTE_SYNC_FAULT`** is the definitive indicator that MIE caught the violation. This is different from a regular `EXC_BAD_ACCESS` crash.

#### 2. MTE State

``` json
"mteState": "enabled"
```

| Aspect         | MIE Crash                  | Regular Crash               |
|----------------|----------------------------|-----------------------------|
| Exception Type | `EXC_GUARD`                | `EXC_BAD_ACCESS`            |
| Flavor         | `GUARD_EXC_MTE_SYNC_FAULT` | `KERN_INVALID_ADDRESS`      |
| Timing         | At corruption point        | When corrupted data is used |
| MTE State      | `"enabled"`                | N/A or `"disabled"`         |
| Page Tags      | Array of 4-bit values      | Not present                 |

### What the Crash Log Tells Us

From this crash log, we can determine:

1.  **MIE was active** (`mteState: enabled`)
2.  **A synchronous MTE fault occurred** (`GUARD_EXC_MTE_SYNC_FAULT`)
3.  **The crash happened in memset** (attempting to write beyond allocation)
4.  **The faulting function was triggerHeapOverflow** (our test function)
5.  **The device was iPhone 18,1** running iOS 26.0.1 (MIE-capable)

Create **YourApp-Bridging-Header.h**:

``` c
#import "MIETest.h"
```

### Step 4: Add SwiftUI Interface

``` swift
import SwiftUI

struct ContentView: View {
    var body: some View {
        VStack(spacing: 20) {
            Text("MIE Test App")
                .font(.largeTitle)

            Button("Test Heap Overflow") {
                testHeapOverflow()
            }
            .buttonStyle(.borderedProminent)

            Button("Test Use-After-Free") {
                testUseAfterFree()
            }
            .buttonStyle(.borderedProminent)
        }
        .padding()
    }
}
```
