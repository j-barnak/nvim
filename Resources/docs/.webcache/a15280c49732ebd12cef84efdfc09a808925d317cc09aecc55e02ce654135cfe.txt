## Int 13/AH=0Ch

### HARD DISK - SEEK TO CYLINDER

```
AH = 0Ch
CH = low eight bits of cylinder number
CL = sector number (bits 5-0)
high two bits of cylinder number (bits 7-6)
DH = head number
DL = drive number (80h = first, 81h = second hard disk)

Return:
CF set on error
CF clear if successful
AH = status (see #00234)
```

[(see #00234)](https://www.ctyme.com/intr/rb-0606.htm#Table234)

**See Also:** [AH=00h](https://www.ctyme.com/intr/rb-0605.htm) - [AH=02h](https://www.ctyme.com/intr/rb-0607.htm) - [AH=0Ah](https://www.ctyme.com/intr/rb-0625.htm) - [AH=47h](https://www.ctyme.com/intr/rb-0714.htm)

**Category: [Bios](https://www.ctyme.com/intr/cat-003.htm) - [Int 13h](https://www.ctyme.com/intr/int-13.htm) - [H](https://www.ctyme.com/intr/alpha-h.htm)**
