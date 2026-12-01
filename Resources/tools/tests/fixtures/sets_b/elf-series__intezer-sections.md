## Overview of The Executable and Linkable Format

The Executable and Linkable Format, also known as ELF, is the generic file format for executables in Linux systems. Generally speaking, ELF files are composed of three major components:

- **ELF Header**
- **Sections**
- **Segments**

Each of these elements play a different role in the linking/loading process of ELF executables. We’ll discuss each of these components and the relationship between segments and sections. First, let’s become familiar with the structure of each constituent:

### ELF Header

The ELF header is denoted by an Elfxx_Ehdr structure. Mainly, this contains general information about the binary. Definitions of these structure’s fields are the following:

- e_ident: Array of 16 bytes containing identification flags about the file, which serve to decode and interpret the file's contents. Examples of these identification flags include:
  - EI_MAG0-3: ELF magic
    ![ELF Header](https://cdn.prod.website-files.com/6a246004d4c8e03752caba5a/6a2d2cbbf599d02e921514b7_6a2d0445b7d2374814cfe22c_Image1.png)
  - EI_CLASS: File class.
  - EI_DATA: File’s data encoding.
  - EI_VERSION: File’s version.
  - EI_OSABI: OS/ABI identification.
  - EI_ABIVERSION: ABI version
  - EI_PAD: Start of padding bytes.
  - EI_NIDENT: Size of ei_ident.

- e_type: Type of executable.
- e_machine: File’s architecture.
- e_version: Object file version.
- e_entry: Entry point of application.
- e_phoff: File offset of the Program Header Table.
- e_shoff: File offset of the Section Header Table.
- e_flags: Processor-specific flags associated with the file.
- e_ehsize: ELF header size.
- e_phentsize: Program Header entry size in Program Header Table.
- e_phnum: Number of Program Headers.
- e_shentsize: Section Header entry size in Section Header Table.
- e_shnum: Number of Section Headers.
- e_shstrndx: index in Section Header Table Denoting Section dedicated to Hold Section names.

In order to preview these fields for a given ELF binary, we can use any ELF parser of choice. A common tool to quickly parse ELF files is the readelf utility from GNU binutils.

In order to use readelf so that we can display the contents of the ELF header for a given executable, we can use the following command:

readelf -h `<executable>`

### Sections

Sections comprise all information needed for linking a target object file in order to build a working executable. (It’s important to highlight that sections are needed on linktime but they are not needed on runtime.) In every ELF executable, there is a Section Header Table. This table is an array of Elfxx_Shdr structures, having one Elfxx_Shdr entry per section. Definitions of these structure’s fields involve:

- sh_name: index of section name in section header string table.
  ![ELF Header](https://cdn.prod.website-files.com/6a246004d4c8e03752caba5a/6a2d2cbcf599d02e921514be_6a2d04465a4de301ec698063_Image2.png)
- sh_type: section type.
- sh_flags: section attributes.
- sh_addr: virtual address of section.
- sh_offset: section offset in disk.
- sh_size: section size.
- sh_link: section link index.
- sh_Info: Section extra information.
- sh_addralign: section alignment.
- sh_entsize: size of entries contained in section.

The following screenshot is a generic Segment layout for a dynamically linked executable:

![generic Segment layout](https://cdn.prod.website-files.com/6a246004d4c8e03752caba5a/6a9731e3a115f0a5bc1788b7_6a973079ed02bab39ca6b17d_elf-format-101-image4-3.webp)

In order to use readelf to display segment information we can execute the following command:

readelf -l `<executable>`

## Summary

Here in Part 1, we’ve covered the basic structures to understand the major components in ELF executables, and have discussed the different fields of Segments and Sections and the relationship between them.

In our next post, we’ll dig deeper into the ELF file structure by covering how ELF Relocations and symbols are handled. Time for Part 2:

- [Part 2 (ELF Relocations and Symbols)](https://intezer.com/blog/executable-linkable-format-101-part-2-symbols)

Or skip ahead to the later posts in this series:

- [Part 3 (Relocations)](https://intezer.com/blog/executable-and-linkable-format-101-part-3-relocations)
- [Part 4 (Dynamic Linking)](https://intezer.com/blog/executable-linkable-format-101-part-4-dynamic-linking)
