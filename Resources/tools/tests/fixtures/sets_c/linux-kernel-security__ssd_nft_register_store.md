# SSD Advisory – Linux Kernel nft_validate_register_store Integer Overflow Privilege Escalation

- [June 4, 2024](https://ssd-disclosure.com/2024/06/04/)
- [SSD Secure Disclosure technical team](https://ssd-disclosure.com/author/ssd-secure-disclosure-technical-team/)
- [Vulnerability publication](https://ssd-disclosure.com/category/vulnerability-publication/)

**Summary**

A vulnerability in the Linux kernel allows local attackers to escalate privileges on affected installations of Linux Kernel. An attacker must first obtain the ability to execute low-privileged code on the target system in order to exploit this vulnerability.

The specific flaw exists within the `netfilter` subsystem. The issue results from the improper management of a reference count. An attacker can leverage this vulnerability to escalate privileges and execute arbitrary code in the context of root.

NOTE: This vulnerability was present only in Debian 11 due to a lack of backporting of the patch to the affected Kernel. The vulnerability was patched only in July 2023.

**Credit**

An independent security researcher working with SSD Secure Disclosure

**Vendor Response**

The vendor (Debian) released an updated kernel in July 2023: [https://tracker.debian.org/news/1449040/accepted-linux-510179-3-source-into-oldstable-security](https://tracker.debian.org/news/1449040/accepted-linux-510179-3-source-into-oldstable-security)

**Affected Versions**

Debian 11 (Linux Kernel 5.10)

**Root Cause Analysis**

The root cause of the vulnerability may be found within the `nft_parse_register` function, within the `/net/netfilter/nf_tables_api.c` file. The following function is used by the expression initialization code to determine which register of the state machine to use when evaluating the expression.

``` cpp
unsigned int nft_parse_register(const struct nlattr *attr)
{
    unsigned int reg;

    reg = ntohl(nla_get_be32(attr));
    switch (reg) {
    case NFT_REG_VERDICT...NFT_REG_4:
        return reg * NFT_REG_SIZE / NFT_REG32_SIZE;
    default:
        return reg + NFT_REG_SIZE / NFT_REG32_SIZE - NFT_REG32_00; // 1
    }
}
EXPORT_SYMBOL_GPL(nft_parse_register);
```

**Exploitation**

To exploit this vulnerability the `nft_payload` expression was used both to leak information from the stack in order to bypass KASLR and to write data [*7*] on the stack in order to gain code execution.

``` cpp
void nft_payload_eval(const struct nft_expr *expr,
              struct nft_regs *regs,
              const struct nft_pktinfo *pkt)
{
    const struct nft_payload *priv = nft_expr_priv(expr);
    const struct sk_buff *skb = pkt->skb;
    u32 *dest = &regs->data[priv->dreg];
    int offset;

    if (priv->len % NFT_REG32_SIZE)
        dest[priv->len / NFT_REG32_SIZE] = 0;

    switch (priv->base) {
    case NFT_PAYLOAD_LL_HEADER:
        if (!skb_mac_header_was_set(skb))
            goto err;

        if (skb_vlan_tag_present(skb)) {
            if (!nft_payload_copy_vlan(dest, skb,
                           priv->offset, priv->len))
                goto err;
            return;
        }
        offset = skb_mac_header(skb) - skb->data;
        break;
    case NFT_PAYLOAD_NETWORK_HEADER:
        offset = skb_network_offset(skb);
        break;
    case NFT_PAYLOAD_TRANSPORT_HEADER:
        if (!pkt->tprot_set)
            goto err;
        offset = pkt->xt.thoff;
        break;
    default:
        BUG();
    }
    offset += priv->offset;

    if (skb_copy_bits(skb, offset, dest, priv->len) < 0) // 7
        goto err;
    return;
err:
    regs->verdict.code = NFT_BREAK;
}
```

By leveraging TCP packets to trigger the vulnerability the exploit overwrites the return address to `tcp_transmit_skb` to redirect execution to the ROP chain that overwrites modprobe.

The exploit provided will start a shell with root privileges.
