## Int 21/AH=E3h/SF=DFh

### Novell NetWare - FILE SERVER - GET LOGICAL RECORDS BY CONNECTION

```
AH = E3h subfn DFh
DS:SI -> request buffer (see #02061)
ES:DI -> reply buffer (see #02062)

Return:
AL = status (00h,C6h) (see #02053)
```

[(see #02061)](https://www.ctyme.com/intr/rb-3571.htm#Table2061) - [(see #02062)](https://www.ctyme.com/intr/rb-3571.htm#Table2062)

**Notes:** This function is supported by Advanced NetWare 2.1+. The calling workstation must have console operator privileges

**See Also:** [AH=E3h/SF=C8h](https://www.ctyme.com/intr/rb-3548.htm) - [AH=E3h/SF=DDh](https://www.ctyme.com/intr/rb-3569.htm) - [AH=E3h/SF=E0h](https://www.ctyme.com/intr/rb-3572.htm) - [rb-3574.htm](https://www.ctyme.com/intr/rb-3574.htm)

**See Also:** [AX=F217h/SF=DFh](https://www.ctyme.com/intr/rb-3827.htm)

```
Format of NetWare "Get Logical Records by Connection" request buffer:

Offset  Size    Description     (Table 02061)
00h    WORD    0005h (length of following data)
02h    BYTE    DFh (subfunction "Get Logical Records By Connection")
03h    WORD    (big-endian) logical connection number
05h    WORD    (big-endian) last record seen (0000h on first call)
```

**See Also:** #02062 - #02238 at AX=F217h/SF=DFh

```
Format of NetWare "Get Logical Records by Connection" reply buffer:

Offset  Size    Description     (Table 02062)
00h    WORD    (call) size of following results record (max 1FEh)
02h    WORD    next request record (place in "last record" field on next call)
0000h if no more locked records
04h    BYTE    number of records following
05h    var     array of Logical Lock Information Records (see #02063)
```

[(see #02063)](https://www.ctyme.com/intr/rb-3571.htm#Table2063)

**See Also:** #02061 - #02238 at AX=F217h/SF=DFh

```
Format of NetWare Logical Lock Information Record:

Offset  Size    Description     (Table 02063)
00h    BYTE    task number
01h    BYTE    lock status (see #02057)
02h    BYTE    length of logical lock's name
03h  N BYTEs   logical lock's name
```

[(see #02057)](https://www.ctyme.com/intr/rb-3569.htm#Table2057)

**See Also:** #02062

**Category: [Netware](https://www.ctyme.com/intr/cat-026.htm) - [Int 21h](https://www.ctyme.com/intr/int-21.htm) - [N](https://www.ctyme.com/intr/alpha-n.htm)**
