# sf::Clock Class Reference

Utility class that measures the elapsed time.

`#include <SFML/System/Clock.hpp>`

## Public Member Functions

- [`Clock()`](#abbc959c7830ca7c3a4da133cb506d3fd) — Default constructor.
- [`Time getElapsedTime() const`](#abe889b42a65bcd8eefc16419645d08a7) — Get the elapsed time.
- [`Time restart()`](#a123e2627f2943e5ecaa1db0c7df3231b) — Restart the clock.

## Detailed Description

Utility class that measures the elapsed time.

[sf::Clock](https://www.sfml-dev.org/documentation/2.6.1/classsf_1_1Clock.html) is a lightweight class for measuring time.

Its provides the most precise time that the underlying OS can achieve (generally microseconds or nanoseconds). It also ensures monotonicity, which means that the returned time can never go backward, even if the system time is changed.

Usage example:

``` cpp
sf::Clock clock;
...
Time time1 = clock.getElapsedTime();
...
Time time2 = clock.restart();
```

The [sf::Time](https://www.sfml-dev.org/documentation/2.6.1/classsf_1_1Time.html) value returned by the clock can then be converted to a number of seconds, milliseconds or even microseconds.

**See also:** [sf::Time](https://www.sfml-dev.org/documentation/2.6.1/classsf_1_1Time.html)

Definition at line [41](https://www.sfml-dev.org/documentation/2.6.1/Clock_8hpp_source.html#l00041) of file [Clock.hpp](https://www.sfml-dev.org/documentation/2.6.1/Clock_8hpp_source.html).

## Constructor & Destructor Documentation

### `sf::Clock::Clock()`

Default constructor.

The clock starts automatically after being constructed.

## Member Function Documentation

### `Time sf::Clock::getElapsedTime() const`

Get the elapsed time.

This function returns the time elapsed since the last call to [restart()](#a123e2627f2943e5ecaa1db0c7df3231b) (or the construction of the instance if [restart()](#a123e2627f2943e5ecaa1db0c7df3231b) has not been called).

**Returns:** [Time](https://www.sfml-dev.org/documentation/2.6.1/classsf_1_1Time.html) elapsed

### `Time sf::Clock::restart()`

Restart the clock.

This function puts the time counter back to zero. It also returns the time elapsed since the clock was started.

**Returns:** [Time](https://www.sfml-dev.org/documentation/2.6.1/classsf_1_1Time.html) elapsed

------------------------------------------------------------------------

The documentation for this class was generated from the following file:

- [Clock.hpp](https://www.sfml-dev.org/documentation/2.6.1/Clock_8hpp_source.html)
