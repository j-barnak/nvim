# Regular expression HOWTO

## Simple patterns

### Matching characters

Most letters and characters will simply match themselves. For example, the regular expression `test` will match the string `test` exactly. (You can enable a case-insensitive mode that would let this RE match `Test` or `TEST` as well; more about this later.)

There are exceptions to this rule; some characters are special *metacharacters*, and don’t match themselves. Instead, they signal that some out-of-the-ordinary thing should be matched, or they affect other portions of the RE by repeating them or changing their meaning. Much of this document is devoted to discussing various metacharacters and what they do.

Here’s a complete list of the metacharacters; their meanings will be discussed in the rest of this HOWTO.

```
. ^ $ * + ? { } [ ] \ | ( )
```

- **`\d`**

  Matches any decimal digit; this is equivalent to the class `[0-9]`.

- **`\D`**

  Matches any non-digit character; this is equivalent to the class `[^0-9]`.

- **`\s`**

  Matches any whitespace character; this is equivalent to the class `[ \t\n\r\f\v]`.

- **`\S`**

  Matches any non-whitespace character; this is equivalent to the class `[^ \t\n\r\f\v]`.

- **`\w`**

  Matches any alphanumeric character; this is equivalent to the class `[a-zA-Z0-9_]`.

- **`\W`**

  Matches any non-alphanumeric character; this is equivalent to the class `[^a-zA-Z0-9_]`.

## Using regular expressions

### The backslash plague

As stated earlier, regular expressions use the backslash character (`'\'`) to indicate special forms or to allow special characters to be used without invoking their special meaning. This conflicts with Python’s usage of the same character for the same purpose in string literals.

Let’s say you want to write a RE that matches the string `\section`, which might be found in a LaTeX file. To figure out what to write in the program code, start with the desired string to be matched. Next, you must escape any backslashes and other metacharacters by preceding them with a backslash, resulting in the string `\\section`. The resulting string that must be passed to [`re.compile()`](../library/re.md#re.compile) must be `\\section`. However, to express this as a Python string literal, both backslashes must be escaped *again*.

| Characters | Stage |
|----|----|
| `\section` | Text string to be matched |
| `\\section` | Escaped backslash for [`re.compile()`](../library/re.md#re.compile) |
| `"\\\\section"` | Escaped backslashes for a string literal |

In short, to match a literal backslash, one has to write `'\\\\'` as the RE string, because the regular expression must be `\\`, and each backslash must be expressed as `\\` inside a regular Python string literal. In REs that feature backslashes repeatedly, this leads to lots of repeated backslashes and makes the resulting strings difficult to understand.

The solution is to use Python’s raw string notation for regular expressions; backslashes are not handled in any special way in a string literal prefixed with `'r'`, so `r"\n"` is a two-character string containing `'\'` and `'n'`, while `"\n"` is a one-character string containing a newline. Regular expressions will often be written in Python code using this raw string notation.

In addition, special escape sequences that are valid in regular expressions, but not valid as Python string literals, now result in a [`SyntaxWarning`](../builtins/exceptions.md#SyntaxWarning) and will eventually become a [`SyntaxError`](../builtins/exceptions.md#SyntaxError), which means the sequences will be invalid if raw string notation or escaping the backslashes isn’t used.

| Regular String  | Raw string     |
|-----------------|----------------|
| `"ab*"`         | `r"ab*"`       |
| `"\\\\section"` | `r"\\section"` |
| `"\\w+\\s+\\1"` | `r"\w+\s+\1"`  |
