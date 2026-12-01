In networking, a protocol is a set of rules that defines standard formats and processes for interpreting raw data sent by computers. Network protocols are like a common language for computers. The computers within a network may use vastly different software and hardware; however, protocols enable them to communicate with each other regardless.

## Why IMAP client protocol?

Network applications use client and server architectures to exchange data. However, data interpretations between client and server are different even if they share the same network protocol specifications. Data interpretation is typically performed by parsers implemented in the respective components following individual specifications. Because of this, researchers have to inspect both the client and server to ensure that the parsers are correctly implemented.

## Understanding the basic IMAP protocol

IMAP client supports a wide range of commands for different IMAP operations. The client command begins an operation and expects a response from the server. Each client command is prefixed with an identifier known as “tag”. This “tag” should be unique for every command sent by client. Generally, a client command looks like this:

`<tag> <command> <arg1 arg2 …>`

It is important that clients must follow the syntax as per specification strictly. It is a syntax error to send a command with missing or extraneous spaces or arguments.

The first thing clients need to do is to make a connection to the remote server on a specific port. In this case, we use openssl to connect to a custom IMAP server from a terminal.

```
$ openssl s_client -connect 192.168.0.2:993 –crlf
... server verifications removed for brevity...
* OK IMAP4rev1 Service Ready
```

Noticed that server status response is prefixed with “*”, called untagged response, that indicates server greeting, or server status that does not indicate the completion of a command (for example, an impending system shutdown alert).

After knowing the folder structure of the mailbox, the client can open a session on the folder using SELECT command so that messages in the mailbox can be accessed.

```
tag4 SELECT "INBOX"
* FLAGS (Seen)
* OK [PERMANENTFLAGS (\*)] Flags permitted
* 1 EXISTS
* OK [UIDNEXT 7] Predicted next UID
* OK [UIDVALIDITY 1] UIDs valid
tag4 OK [READ-WRITE] SELECT completed
```

When a selected state is returned, the server must send the above untagged data to the client before returning an OK to the client. If the selected state is established successfully, the client is said to be in the selected state and it can search and download messages from the mailbox.

Some clients provides preview of the email message. This can be done by using FETCH command to download the message header only. While UID FETCH command will download the whole email message and store it locally in the client application.

```
tag6 UID FETCH 6 (RFC822.HEADER BODY.PEEK[1])
* 1 FETCH (RFC822.HEADER {194}
From: contact@example.org
To: contact@example.org
Subject: A little message, just for you
Date: Wed, 22 Mar 2022 14:31:59 +0000
Message-ID: <0000000@localhost/>
Content-Type: text/plain

 BODY[1] {11}
Hi there :) UID 6)
tag6 OK UID FETCH completed
```

![IMAP client-server’s state and flow diagram. Adapted from IETF Internet Message Access Protocol (IMAP) - Version 4rev2](https://www.fortinet.com/blog/threat-research/analyzing-microsoft-imap-client-protocol/_jcr_content/root/responsivegrid/image_115293483.img.png/1659544436002/fig1ag.png)

Figure 1: IMAP client-server’s state and flow diagram. Adapted from IETF Internet Message Access Protocol (IMAP) - Version 4rev2

```
0:000> bp  InternetMail!ImapCommunicationManager::_IssueCommandRaw+0x2b ".printf \"_SendText: %ma\\n\", rdx;gc"
breakpoint 0 redefined
0:000> g
ModLoad: 00007ff9`8fcc0000 00007ff9`8fd9b000   c:\windows\system32\efswrt.dll
ModLoad: 00007ff9`a22a0000 00007ff9`a22e5000   C:\Windows\SYSTEM32\feclient.dll
ModLoad: 00000241`a5a30000 00000241`a5a34000   C:\Windows\System32\UserDataAccessRes.dll
```

Listing 1: Debugger output IMAP commands sent by a Windows Mail client

Here, our mutation approach focuses on IMAP responses for NAMESPACE, LIST, SELECT, SEARCH, and FETCH commands. We decided to skip fuzzing the UID FETCH command because this response handler involves read/write to a message database in the local filesystem. Unfortunately, this operation cannot be trivially implemented for our case, even if WTF provides an I/O subsystem emulation framework by default. We thought this was a fair tradeoff as most of the important parsing operations, such as message header parsers, take place in the FETCH command.

```
{
  "Packets": [
    {
      "Command": "NAMESPACE",
      "ResponseParams": [
        [
          "NIL NIL ((\"\" \".\"))"
        ]
      ],
      "ResponseStatus": "OK",
      "ResponseTag": "A6",
      "ResponseType": 42
```

Listing 2: Sample IMAP response input test case

```
__int64 __fastcall AggregateAccountSyncStats(
       GUID* AccountGuid,
       __int64 a2,
       struct SyncStatsHelpers::AccountStatSingletons** a3)
{
       SyncStates = 0i64;
       hr = SyncStatsHelpers::_LookupAccountSyncStats(AccountGuid, (SyncStates_t*)&SyncStates, a3);
       if (hr >= 0)
```

Listing 13: Session synchronization stats being pushed to the registry key

## Conclusion

Our fuzzer module did not discover any vulnerabilities at the time of writing, and our attempt to find potential memory corruption issues through a manual code audit did not yield any results. However, we did learn a lot in the process of fuzzing the Microsoft IMAP client. The key takeaway of this research project is that we learned more about WTF fuzzer and gained some hands-on experience using it with a real-world target. And while there are still some challenges we did not cover in this article, this tool is definitely one of the must-have tools for security researchers for black-box fuzzing.

*Learn more about Fortinet’s* [*FortiGuard Labs*](https://www.fortinet.com/fortiguard/labs?utm_source=blog&utm_campaign=fortiguard-labs) *threat research and intelligence organization and the FortiGuard Security Subscriptions and Services* [*portfolio*](https://www.fortinet.com/fortiguard/labs?tab=security-bundles&utm_source=blog&utm_campaign=security-bundles)*.*
