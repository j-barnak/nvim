# Configuring a CMake Project

Separate our core logic into libraries, configure CMake for multiple targets, and apply hardware-aware optimizations.

We will be using **CMake**. It is important to understand that CMake is not a build system itself; it is a *build system generator*. You describe your project in a file called `CMakeLists.txt`. CMake reads that file and generates the actual build instructions for your specific environment.

![Diagram showing the CMake generation process](https://www.studyplan.dev/_next/image?url=https%3A%2F%2Fryanm-sp2-chatstoragesta-chatreferencebucketab9aa-t2ucc5t2x724.s3.eu-west-1.amazonaws.com%2Fimages%2Fcmake-generation.png&w=3840&q=75)

If you are on Linux, it might generate a `Makefile`. If you are on Windows and have Visual Studio installed, it might generate a Visual Studio Solution (`.sln`). This allows us to write our configuration once and have it work on any machine.

We cover CMake in detail in a [dedicated course](https://www.studyplan.dev/cmake/why-cmake). For this course, we will move much faster and focus specifically on the configurations that impact performance analysis.

Of course, more complex projects can span across many more libraries, but for our simple project, we will organize our filesystem into these three distinct subdirectories:

``` text
MyProject/
├── CMakeLists.txt        (The Root)
├── CMakePresets.json     (Build configurations)
├── dsa_core/             (The Library)
│   ├── CMakeLists.txt
│   ├── include/
│   │   └── dsa/
│   │       └── vector.h
│   └── src/
│       └── vector.cpp
├── dsa_app/              (The Main Application)
│   ├── CMakeLists.txt
│   └── main.cpp
└── benchmarks/           (We will add this next lesson)
    ├── CMakeLists.txt
    └── main.cpp
```

### The Root Configuration

Let's start by creating the root `CMakeLists.txt`. Its primary job is to define the project-wide standards and orchestrate the subdirectories.

**CMakeLists.txt**

``` cmake
cmake_minimum_required(VERSION 3.20)

# Define the project name and language
project(DsaCourse VERSION 1.0 LANGUAGES CXX)

# Enforce a global standard
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Add our subdirectories
add_subdirectory(dsa_core)
add_subdirectory(dsa_app)

# We will add this in the next lesson
# add_subdirectory(benchmarks)
```

## Defining the Core Library

Now we move into the `dsa_core` folder, which is where we'll place all our shared code. We will define this as a **library target**.

In CMake, `add_library()` tells the build system to compile code into a binary archive but *not* into an executable program. This archive waits to be linked to other programs later.

We will also add a simple placeholder class here, `MyVector`, just so we can confirm everything is working.

**dsa_core/CMakeLists.txt**

``` cmake
# Create the library target.
# We start with just one source file.
add_library(dsa_core
  src/vector.cpp
)

# Define the "Public" interface.
# Any target that links to 'dsa_core' will automatically
# get 'include/' added to their search path.
target_include_directories(dsa_core PUBLIC include)

# Enable standard compiler warnings
if(MSVC)
  target_compile_options(dsa_core PRIVATE /W4)
else()
  target_compile_options(dsa_core PRIVATE -Wall -Wextra -pedantic)
endif()
```

**dsa_core/include/dsa/vector.h**

``` cpp
#pragma once
#include <vector>

namespace dsa {
class MyVector {
public:
  std::vector<int> data;
  void push_back(int value);
};
}
```

**dsa_core/src/vector.cpp**

``` cpp
#include "dsa/vector.h"

namespace dsa {
void MyVector::push_back(int value) {
  data.push_back(value);
}
}
```

Note that the intermediate `dsa` directory between `include/` and `vector.h` is intentional. In larger projects, this "namespaced include" technique makes it easier to tell what our `#include` directives are doing:

``` cpp
// Before - where is this file coming from?
#include <vector.h>

// After - we're clearly using the dsa library
#include <dsa/vector.h>
```

To simplify this, we will use a `CMakePresets.json` file in our root directory. This allows us to define standard configurations that we can apply with a single command later:

**CMakePresets.json**

``` json
{
  "version": 3,
  "configurePresets": [{
    "name": "release",
    "binaryDir": "${sourceDir}/build/release",
    "cacheVariables": {
      "CMAKE_BUILD_TYPE": "Release"
    }
  }],
  "buildPresets": [{
    "name": "release",
    "configurePreset": "release",
    "configuration": "Release"
  }]
}
```

### Using `march=native`

We can tell the compiler to generate code specifically for the CPU it is currently running on. On GCC and Clang, this flag is `-march=native`. MSVC doesn't have a direct equivalent, but `/arch:AVX2` is a fairly common standard for modern PCs.

We will apply these flags specifically to our `dsa_core` library. Because `dsa_core` is linked into both our primary application and, later, our benchmarking application; optimizing it here will apply it to both.

Let's update `dsa_core/CMakeLists.txt`:

**dsa_core/CMakeLists.txt**

``` cmake
# ...

# Enable Architecture-Specific Optimizations for Release Builds
# -march=native allows the compiler to use instructions specific
# to your CPU (like AVX)
if(CMAKE_CXX_COMPILER_ID MATCHES "Clang" OR CMAKE_CXX_COMPILER_ID MATCHES "GNU")
  target_compile_options(dsa_core PRIVATE
    $<$<CONFIG:Release>:-O3 -march=native>
  )
elseif(MSVC)
  target_compile_options(dsa_core PRIVATE
    $<$<CONFIG:Release>:/O2 /arch:AVX2>
  )
endif()
```

Notice the use of generator expressions: `$<$<CONFIG:Release>:...>`. This ensures these flags are *only* applied when we are building in release mode. We don't want to optimize our debug builds, or we'll lose the ability to step through them easily.

If our build was successful, and we pay attention to the output, we should see where our executable was created. The location depends on our build system, but will often be something like `build\dsa_app\Release\dsa_app`, with an additional `.exe` extension if on Windows.

We can run it from the same terminal window:

``` sh
.\build\dsa_app\Release\dsa_app.exe
```

``` text
Application Running. Vector size: 1
```

## Summary

We have now laid the foundations for a build environment that will let us do performance analysis. Here are the key points:

1.  **Structure**: We separated our project into `dsa_core` (library) and `dsa_app` (executable). This modular design allows us to easily attach a benchmarking suite in the next lesson.
2.  **Build Type**: We prioritized `Release` mode to strip away debug overhead and enable the optimizer.
3.  **Hardware Access**: We used `march=native` to allow the compiler to use every feature of our specific CPU.
4.  **Global Optimization**: We enabled **LTO** to allow the compiler to inline functions across the boundary between our library and our applications.

In the next lesson, we will implement the third component of our architecture: the `benchmarks` directory. We will integrate **Google Benchmark** to measure our code.
