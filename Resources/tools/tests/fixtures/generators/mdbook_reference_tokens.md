# Tokens

## Literals

Literals are tokens used in [literal expressions](https://doc.rust-lang.org/reference/expressions/literal-expr.html).

### Examples

#### Characters and strings

|  | Example | `#` sets[^1] | Characters | Escapes |
|----|----|----|----|----|
| [Character](#character-literals) | `'H'` | 0 | All Unicode | [Quote](#quote-escapes) & [ASCII](#ascii-escapes) & [Unicode](#unicode-escapes) |
| [String](#string-literals) | `"hello"` | 0 | All Unicode | [Quote](#quote-escapes) & [ASCII](#ascii-escapes) & [Unicode](#unicode-escapes) |
| [Raw string](#raw-string-literals) | `r#"hello"#` | <256 | All Unicode | `N/A` |
| [Byte](#byte-literals) | `b'H'` | 0 | All ASCII | [Quote](#quote-escapes) & [Byte](#byte-escapes) |
| [Byte string](#byte-string-literals) | `b"hello"` | 0 | All ASCII | [Quote](#quote-escapes) & [Byte](#byte-escapes) |
| [Raw byte string](#raw-byte-string-literals) | `br#"hello"#` | <256 | All ASCII | `N/A` |
| [C string](#c-string-literals) | `c"hello"` | 0 | All Unicode | [Quote](#quote-escapes) & [Byte](#byte-escapes) & [Unicode](#unicode-escapes) |
| [Raw C string](#raw-c-string-literals) | `cr#"hello"#` | <256 | All Unicode | `N/A` |

#### ASCII escapes

|        | Name                                                    |
|--------|---------------------------------------------------------|
| `\x41` | 7-bit character code (exactly 2 hex digits, up to 0x7F) |
| `\n`   | Newline                                                 |
| `\r`   | Carriage return                                         |
| `\t`   | Tab                                                     |
| `\\`   | Backslash                                               |
| `\0`   | Null                                                    |

> [!NOTE] 2021 Edition differences
> C string literals are accepted in the 2021 edition or later. In earlier editions the token `c""` is lexed as `c ""`.

> [!NOTE]
> See the [syntax index](https://doc.rust-lang.org/reference/syntax-index.html#operators-and-punctuation) for links to how punctuation characters are used.

[^1]: The number of `#`s on each side of the same literal must be equivalent.

[^2]: All number literals allow `_` as a visual separator: `1_234.0E+18f64`

[^3]: See [lex.token.literal.char-escape.unicode](https://doc.rust-lang.org/reference/tokens.html#r-lex.token.literal.char-escape.unicode).
