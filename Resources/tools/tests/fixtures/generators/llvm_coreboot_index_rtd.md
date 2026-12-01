# Welcome to the coreboot documentation

This is the developer documentation for [coreboot](https://coreboot.org). It is built from Markdown files in the [Documentation](https://review.coreboot.org/plugins/gitiles/coreboot/+/refs/heads/main/Documentation/) directory in the source code.

## Spelling of coreboot

The correct spelling of coreboot is completely in lower case characters and in one word without a space between the two parts.

## Getting the source code

coreboot is primarily developed in the [git](https://review.coreboot.org/plugins/gitiles/coreboot) version control system, using [Gerrit](https://review.coreboot.org) to manage contributions and code review.

In general we try to keep the `main` branch in the repository functional for all hardware we support. So far, the only guarantee we can make is that the main branch will (nearly) always build for all boards in a standard configuration.

However, we’re continually working on improvements to our infrastructure to get better in that respect, e.g. by setting up boot testing facilities. This is obviously more complex than regular integration testing, so progress is slow.

### What our releases mean

We also schedule two source code releases every year, around April and October. These releases see some very limited testing and mostly serve as synchronization points for deprecation notices and for other projects such as external distributions.

This approach and terminology differs somewhat from how other projects handle releases where releases are well-tested artifacts and the development repository tends to be unstable. The “rolling release” model of some projects, for example OpenBSD, is probably the closest cousin of our approach.

Contents:

- [Getting Started](https://doc.coreboot.org/getting_started/index.html)
- [Tutorial](https://doc.coreboot.org/tutorial/index.html)
- [Contributing](https://doc.coreboot.org/contributing/index.html)
