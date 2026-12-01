````
Message-ID: 
 <SA1PR06MB8071EFD7F55B335FB7D01E87D8769@SA1PR06MB8071.namprd06.prod.outlook.com>
Date: Mon, 29 Aug 2022 19:26:39 +0000
From: Alejandro Guerrero <aguerrero@...lys.com>
To: "oss-security@...ts.openwall.com" <oss-security@...ts.openwall.com>
Subject: N-day exploit for CVE-2022-2586: Linux kernel nft_object UAF

Hi all,

I developed an N-day exploit for CVE-2022-2586. Here is a short writeup and an exploit is attached.

# Exploiting CVE-2022-2586: Linux kernel nft_object use-after-free

On the 9th of August, patches for a vulnerability in the Linux kernel used in Pwn2Own Vancouver (CVE-2022-2586) were made public.

Thanks to [Team Orca of Sea Security](https://twitter.com/Seasecresponse) for this amazing discovery.

The vulnerability is a Use-After-Free (UAF) in nf_tables, that makes it possible to escalate privileges from any user to root, and it is present since kernel version v3.16-rc1. To exploit this bug we need to enter a new network namespace to obtain `CAP_NET_ADMIN` (i.e: unprivileged user namespaces must be enabled, which is the case on most Linux distributions nowadays).

Our exploit has been tested in a Ubuntu 20.04 with kernel 5.12.13.

In this post we will analyze the process we adopted to exploit this use-after-free to achieve Local Privilege Escalation (LPE), bypassing all the default mitigations (SMEP, SMAP, KASLR, Heap randomization, ...)

# Vulnerability analysis

The vulnerability is located in the netfilter subsystem. A feature in netfilter allows referencing sets from other tables in the same batch, so you are in the context of a specific table A, and are able to operate with a set in table B by using its `SET_ID`. This way you can cross-reference objects from the current table, and references will be created in the set from the second table.

Once the first table is removed, all the member objects, as well as the table itself, are kfree()'d, but the references will be kept in the second table, so we can reach a use-after-free condition.

When we provide a `SET_ID` to lookup a set, this is the general involved function:

```c
struct nft_set *nft_set_lookup_global(const struct net *net,
                                                  const struct nft_table *table,
                                                  const struct nlattr *nla_set_name,
                                                  const struct nlattr *nla_set_id,
                                                  u8 genmask)
{
           struct nft_set *set;

           set = nft_set_lookup(table, nla_set_name, genmask);
           if (IS_ERR(set)) {
                      if (!nla_set_id)
                                 return set;

                      set = nft_set_lookup_byid(net, nla_set_id, genmask);
           }
           return set;
}
EXPORT_SYMBOL_GPL(nft_set_lookup_global);
```

[...]


- \[6\] [https://ubuntu.com/security/CVE-2022-2586](https://ubuntu.com/security/CVE-2022-2586)
- \[7\] [https://security-tracker.debian.org/tracker/CVE-2022-2586](https://security-tracker.debian.org/tracker/CVE-2022-2586)
- \[8\] [https://access.redhat.com/security/cve/cve-2022-2586](https://access.redhat.com/security/cve/cve-2022-2586)


Content of type "text/html" skipped

View attachment "exploit.c" of type "text/plain" (34180 bytes)
````
