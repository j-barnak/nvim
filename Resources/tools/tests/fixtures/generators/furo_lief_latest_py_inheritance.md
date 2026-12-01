# Python

## Symbol Version Auxiliary

![Inheritance diagram](https://lief.re/doc/latest/_images/inheritance-96220983250d142a31842db3c0ad367f968c549d.png)

### `class lief.ELF.SymbolVersionAux`

Bases: `Object`

Class which represents an Auxiliary Symbol version

#### `property name → str | bytes`

Symbol’s name (e.g. `GLIBC_2.2.5`)

## Stack Size

![Inheritance diagram](https://lief.re/doc/latest/_images/inheritance-3b48490567df24ad744b2f66ded30d0f6fe03edb.png)

### `class lief.ELF.StackSize`

Bases: [`Property`](#lief.ELF.NoteGnuProperty.Property)

This class provides an interface over the `GNU_PROPERTY_STACK_SIZE` property This property can be used by the loader to raise the stack limit.

#### `property stack_size → int`
