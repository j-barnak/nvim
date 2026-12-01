## Int 12

### BIOS - GET MEMORY SIZE

```
Return:
AX = kilobytes of contiguous memory starting at absolute address 00000h
```

**Note:** This call returns the contents of the word at 0040h:0013h; in PC and XT, this value is set from the switches on the motherboard

**See Also:** [INT 11"BIOS"](https://www.ctyme.com/intr/rb-0575.htm) - [INT 2F/AX=4A06h](https://www.ctyme.com/intr/rb-4820.htm) - [INT 4C"Tandy 2000"](https://www.ctyme.com/intr/rb-6276.htm) - MEM 0040h:0013h

**Category: [Bios](https://www.ctyme.com/intr/cat-003.htm) - [Int 12h](https://www.ctyme.com/intr/int-12.htm) - [B](https://www.ctyme.com/intr/alpha-b.htm)**
