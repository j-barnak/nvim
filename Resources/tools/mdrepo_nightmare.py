#!/usr/bin/env python3
"""The Nightmare course (guyinatuxedo/nightmare) as a chapter book.

Used by mdrepo_build.py:

    git clone --depth 1 https://github.com/guyinatuxedo/nightmare \\
        ~/.cache/nvim/docs-html/repos/nightmare
    python3 mdrepo_build.py nightmare-binary-exploitation \\
        ~/.cache/nvim/docs-html/repos/nightmare \\
        <docs>/books/books-security/nightmare-binary-exploitation

Only the writing is taken (the README, then every module's markdown in module
order), not the challenge binaries, which are most of the repository.  The
chapter table below is the book's order and its file names: the module titles
come from the README's index and were fixed when the book was first frozen, so
they are recorded rather than re-derived.

What is done to each chapter (the source is otherwise untouched):

  title      the first heading is the h1 (upstream starts some chapters at h2
             and repeats one heading across the three "edit free chunk"
             explanations, which get their file title instead); later
             headings nest without level skips (mdfix.fix_headings).
  fences     the upstream fences carry no language (3 of 1,420 do).  Each is
             labelled from its content where that is unambiguous: c (Ghidra
             output and sources), python (pwntools scripts), asm (objdump and
             Ghidra listings), console ("$ cmd" transcripts), pycon, and text
             for debugger sessions, program output and layouts.  The rest stay
             bare (mdfix.sniff_fence).
  URL fences a fence holding nothing but URLs becomes a list of links.
  commands   a command written as a lone code span under its sentence becomes
             its own paragraph; fences get a blank line on both sides.
  image      the one picture the course ships (the demovfuscator flow graph)
             is shown after the command that draws it.
  blanks     trailing blanks (accidental hard breaks) are dropped
             (mdrepo_polish.squeeze); the one unfilled "<CHEATSHEET>"
             placeholder is a code span (PATCHES).
  README     upstream opens with an "UPDATED" notice above the title: the
             title comes first, the notice becomes a callout under it.
"""
import os
import re

import mdfix
import mdrepo_polish

CHAPTERS = [
    ('README.md', 'Nightmare - Introduction'),
    ('modules/00-intro/readme.md', 'Intro to the Project'),
    ('modules/01-intro_assembly/assembly/readme.md', 'Intro to Assembly - Introduction to Assembly'),
    ('modules/01-intro_assembly/reversing_assembly/readme.md', 'Intro to Assembly - Assembly Reversing Problems'),
    ('modules/02-intro_tooling/gdb-gef/readme.md', 'Intro to Tooling - gdb-gef'),
    ('modules/02-intro_tooling/gdb-gef/symbols.md', 'Intro to Tooling - gdb-gef - Symbols'),
    ('modules/02-intro_tooling/ghidra/readme.md', 'Intro to Tooling - ghidra'),
    ('modules/02-intro_tooling/pwninit/pwninit.md', 'Intro to Tooling - Pwninit Intro'),
    ('modules/02-intro_tooling/pwntools/readme.md', 'Intro to Tooling - pwntools intro'),
    ('modules/03-beginner_re/csaw18_x86tour_pt1/readme.md', 'Beginner RE - Csaw 2018 Tour of x86 pt 1'),
    ('modules/03-beginner_re/csaw19_beleaf/readme.md', 'Beginner RE - CSAW 2019 beleaf'),
    ('modules/03-beginner_re/helithumper_re/readme.md', 'Beginner RE - helithumper re'),
    ('modules/03-beginner_re/pico18_strings/readme.md', 'Beginner RE - pico ctf 2018 strings'),
    ('modules/04-bof_variable/csaw18_boi/Readme.md', 'Buffer Overflow of Variables - Csaw 2018 Quals Boi'),
    ('modules/04-bof_variable/tamu19_pwn1/Readme.md', 'Buffer Overflow of Variables - Tamu19 pwn1'),
    ('modules/04-bof_variable/tw17_justdoit/readme.md', 'Buffer Overflow of Variables - Just Do It!'),
    ('modules/05-bof_callfunction/csaw16_warmup/readme.md', 'Buffer Overflow Call Function - Csaw 2016 Quals Warmup'),
    ('modules/05-bof_callfunction/csaw18_getit/readme.md', 'Buffer Overflow Call Function - Csaw Quals 2018 Get It'),
    ('modules/05-bof_callfunction/tu17_vulnchat/readme.md', 'Buffer Overflow Call Function - tuctf 2017 vulnchat'),
    ('modules/5.1-mitigation_aslr_pie/readme.md', 'aslr-pie intro'),
    ('modules/06-bof_shellcode/csaw17_pilot/readme.md', 'Buffer Overflow Call Shellcode - Csaw 2017 pilot'),
    ('modules/06-bof_shellcode/tamu19_pwn3/readme.md', 'Buffer Overflow Call Shellcode - Tamu 2019 Pwn 3'),
    ('modules/06-bof_shellcode/tu18_shellaeasy/readme.md', 'Buffer Overflow Call Shellcode - Tuctf 2018 shella-easy'),
    ('modules/6.1-mitigation_nx/readme.md', 'nx intro'),
    ('modules/07-bof_static/bkp16_simplecalc/readme.md', 'ROP Chain Statically compiled - Boston Key Part 2016 Simple Calc'),
    ('modules/07-bof_static/dcquals16_feedme/readme.md', 'ROP Chain Statically compiled - defcon quals 2016 feedme'),
    ('modules/07-bof_static/dcquals19_speedrun1/readme.md', 'ROP Chain Statically compiled - Defcon Quals 2019 Speedrun1'),
    ('modules/7.1-mitigation_canary/readme.md', 'stack canary intro'),
    ('modules/7.2-mitigation_relro/readme.md', 'relro intro'),
    ('modules/08-bof_dynamic/csaw19_babyboi/readme.md', 'ROP Dynamically Compiled - Csaw 2019 Babyboi'),
    ('modules/08-bof_dynamic/csawquals17_svc/readme.md', 'ROP Dynamically Compiled - Csaw 2017 Quasl SVC'),
    ('modules/08-bof_dynamic/fb19_overfloat/readme.md', 'ROP Dynamically Compiled - Facebook CTF 2019 Overfloat'),
    ('modules/08-bof_dynamic/hs19_storytime/readme.md', 'ROP Dynamically Compiled - hs 2019 storytime'),
    ('modules/08-bof_dynamic/utc19_shellme/readme.md', 'ROP Dynamically Compiled - Utc 2019 shellme'),
    ('modules/09-bad_seed/h3_time/readme.md', 'Bad Seed - h3 time'),
    ('modules/09-bad_seed/hsctf19_tuxtalkshow/readme.md', 'Bad Seed - hsctf 2019 tux talk show'),
    ('modules/09-bad_seed/sunshinectf17_prepared/readme.md', 'Bad Seed - Sunshine CTF 2017 Prepared'),
    ('modules/10-fmt_strings/backdoor17_bbpwn/readme.md', 'Format strings - Backdoorctf 17 bbpwn'),
    ('modules/10-fmt_strings/pico18_echo/readme.md', 'Format strings - Picoctf 2018 echo'),
    ('modules/10-fmt_strings/tw16_greeting/readme.md', 'Format strings - Tokyowesterns 2016 greeting'),
    ('modules/10-fmt_strings/watevrctf19_betstar/readme.md', 'Format strings - Watevr ctf 2019 betstar5000'),
    ('modules/11-index/csaw18_doubletrouble/readme.md', 'Index Array - Csaw 2018 doubletrouble Pwn 200 (The Floating)'),
    ('modules/11-index/dcq16_xkcd/readme.md', 'Index Array - Defcon Quals 2016 xkcd'),
    ('modules/11-index/sunshinectf2017_alternatesolution/readme.md', 'Index Array - Sunshine CTF 2017 Alternate Solution'),
    ('modules/11-index/swampctf19_dreamheaps/readme.md', 'Index Array - Dream Heap'),
    ('modules/12-z3/hs19_abyte/readme.md', 'Z3 - hsctf 2019 A-Byte'),
    ('modules/12-z3/tokyowesterns17_revrevrev/readme.md', 'Z3 - Tokyowesterns rev_rev_rev'),
    ('modules/12-z3/tuctf_future/readme.md', 'Z3 - future'),
    ('modules/13-angr/defcamp_r100/readme.md', 'Angr - defcamp 2015 quals r100'),
    ('modules/13-angr/plaid19_icancount/readme.md', 'Angr - Plaid CTF 2019'),
    ('modules/13-angr/securityfest_fairlight/readme.md', 'Angr - Securityfest 2019 fairlight'),
    ('modules/14-ret_2_system/asis17_marymorton/readme.md', 'Ret2system - Mary Morton'),
    ('modules/14-ret_2_system/hxp18_poorCanary/readme.md', 'Ret2system - Hxp 2018 poor canary'),
    ('modules/14-ret_2_system/tu_guestbook/readme.md', 'Ret2system - guestbook'),
    ('modules/15-partial_overwrite/hacklu15_stackstuff/readme.md', 'Partial Overwrite - hacklu 2015 stackstuff'),
    ('modules/15-partial_overwrite/tamu19_pwn2/readme.md', 'Partial Overwrite - tamu 2019 pwn2'),
    ('modules/15-partial_overwrite/tuctf17_vulnchat2/readme.md', 'Partial Overwrite - Tuctf 2017 vuln chat 2'),
    ('modules/16-srop/backdoor_funsignals/readme.md', 'SROP - Backdoorctf Funsignals'),
    ('modules/16-srop/csaw19_smallboi/readme.md', 'SROP - Csaw 2019 Smallboi'),
    ('modules/16-srop/inctf17_stupidrop/readme.md', 'SROP - Inctf 2017 stupidrop'),
    ('modules/16-srop/swamp19_syscaller/readme.md', 'SROP - Swamp ctf 2019 syscaller'),
    ('modules/17-stack_pivot/dcquals19_speedrun4/readme.md', 'Stack Pivot - Partial Overwrite - Defcon Quals 2019 Speedrun 4'),
    ('modules/17-stack_pivot/insomnihack18_onewrite/readme.md', 'Stack Pivot - Partial Overwrite - insomnihack 2018 onewrite'),
    ('modules/17-stack_pivot/seccon19_sum/readme.md', 'Stack Pivot - Partial Overwrite - Seccon 2019 Quals Sum'),
    ('modules/17-stack_pivot/xctf16_b0verflow/readme.md', 'Stack Pivot - Partial Overwrite - xctf16_b0verflow'),
    ('modules/18-ret2_csu_dl/0ctf18_babystack/readme.md', 'Ret2Csu - Ret2dl - 0ctf 2018 Babystack'),
    ('modules/18-ret2_csu_dl/ropemporium_ret2csu/readme.md', 'Ret2Csu - Ret2dl - ROPEmporium ret2csu'),
    ('modules/19-shellcoding_pt1/csaw18_shellpointcode/readme.md', 'Shellcoding pt 1 - Csaw 2018 Shellpointcode'),
    ('modules/19-shellcoding_pt1/defconquals19_s3/readme.md', 'Shellcoding pt 1 - Defcon Quals 2019 Speedrun---03'),
    ('modules/19-shellcoding_pt1/defconquals19_s6/readme.md', 'Shellcoding pt 1 - Defcon Quals 2019 Speedrun-006'),
    ('modules/20-patching_and_jumping/csawquals16_gametime/readme.md', 'Patching-Jumping - Csaw 2016 Quals Gametime'),
    ('modules/20-patching_and_jumping/dcquals18_elfcrumble/readme.md', 'Patching-Jumping - Elf Crumble'),
    ('modules/20-patching_and_jumping/plaid19_ppp/readme.md', 'Patching-Jumping - Plaid Party Planning III'),
    ('modules/21-dot_net/bikinibonanza/readme.md', '.NET Reversing - Csaw 2013 bikinibonanza'),
    ('modules/21-dot_net/dot_net/readme.md', '.NET Reversing - Csaw 2013 dotnet'),
    ('modules/21-dot_net/whitehat18_re06/readme.md', '.NET Reversing - Whitehat 2018 re06'),
    ('modules/22-movfuscation/asis18_babyc/readme.md', 'Movfuscation - Asis 2018 Quals Babyc'),
    ('modules/22-movfuscation/recon_movfuscated/readme.md', 'Movfuscation - REcon movfuscation'),
    ('modules/22-movfuscation/swamp19_future/readme.md', 'Movfuscation - future_fun'),
    ('modules/23-custom_architecture/h3_h3machine0/readme.md', 'Custom Architectures - h3 h3machine 0'),
    ('modules/23-custom_architecture/h3_h3machine1/readme.md', 'Custom Architectures - h3 h3machine1'),
    ('modules/23-custom_architecture/h3_h3machine2/readme.md', 'Custom Architectures - h3 h3machine2'),
    ('modules/23-custom_architecture/h3_h3machine3/readme.md', 'Custom Architectures - h3 h3machine3'),
    ('modules/24-heap_overflow/protostar_heap0/readme.md', 'Basic Heap overflow - protostar heap 0'),
    ('modules/24-heap_overflow/protostar_heap1/readme.md', 'Basic Heap overflow - exploit_exercises protostar heap 1'),
    ('modules/24-heap_overflow/protostar_heap2/reamdme.md', 'Basic Heap overflow - Protostar Heap 2'),
    ('modules/25-heap/Readme.md', 'Intro to heap exploitation - binning - Heap Exploitation'),
    ('modules/26-heap_grooming/explanation_heap_grooming/readme.md', 'Heap Grooming Explanation'),
    ('modules/26-heap_grooming/pico_areyouroot/readme.md', 'Heap Grooming - pico ctf are you root'),
    ('modules/26-heap_grooming/swamp19_heapgolf/readme.md', 'Heap Grooming - heap_golf'),
    ('modules/27-edit_free_chunk/double_free_explanation/readme.md', 'Edit Freed Chunk (pure explanation) - Double Free Explanation'),
    ('modules/27-edit_free_chunk/heap_consolidation_explanation/readme.md', 'Edit Freed Chunk (pure explanation) - Heap Consolidation Explanation'),
    ('modules/27-edit_free_chunk/uaf_explanation/readme.md', 'Edit Freed Chunk (pure explanation) - Uaf Explanation'),
    ('modules/28-fastbin_attack/0ctf_babyheap/readme.md', 'Fastbin Attack - 0ctf babyheap'),
    ('modules/28-fastbin_attack/csaw17_auir/readme.md', 'Fastbin Attack - csaw 2017 auir'),
    ('modules/28-fastbin_attack/explanation_fastbinAttack/readme.md', 'fastbin attack explanation'),
    ('modules/29-tcache/dcquals19_babyheap/readme.md', 'tcache - dcquals 2019 babyheap'),
    ('modules/29-tcache/plaid19_cpp/readme.md', 'tcache - plaidctf 2019 cpp'),
    ('modules/29-tcache/tcache_explanation/readme.md', 'tcache attack explanation'),
    ('modules/30-unlink/hitcon14_stkof/readme.md', 'unlink - Hitcon 2014 stkof'),
    ('modules/30-unlink/unlink_explanation/readme.md', 'Unlink explanation'),
    ('modules/30-unlink/zctf16_note2/readme.md', 'unlink - zctf 2016 note2'),
    ('modules/31-unsortedbin_attack/0ctf16_zerostorage/README.md', 'Unsorted Bin Attack - 0ctf 2016 - Zerostorage'),
    ('modules/31-unsortedbin_attack/hitcon_magicheap/readme.md', 'Unsorted Bin Attack - Hitcon Training Magicheap'),
    ('modules/31-unsortedbin_attack/unsorted_explanation/readme.md', 'Unsorted Bin Attack - Unsorted Bin Explanation'),
    ('modules/32-largebin_attack/largebin_explanation0/README.md', 'Large Bin Attack Explannation pt 0'),
    ('modules/32-largebin_attack/largebin_explanation1/readme.md', 'Large Bin Attack Explanation pt 1'),
    ('modules/33-custom_misc_heap/csaw17_minesweeper/readme.md', 'Custom Malloc - Csaw 2017 Minesweeper'),
    ('modules/33-custom_misc_heap/csaw18_alienVSsamurai/readme.md', 'Custom Malloc - Csaw 2018 AlienVSSamurai'),
    ('modules/33-custom_misc_heap/csaw19_traveller/readme.md', 'Custom Malloc - Csaw 2019 traveller'),
    ('modules/34-emulated_targets/csaw15_hackingtime/readme.md', 'Qemu - Emulated Targets - CSAW 2015 Hackingtime'),
    ('modules/34-emulated_targets/csaw17_realism/readme.md', 'Qemu - Emulated Targets - Csaw 17 Reversing 400 Realism'),
    ('modules/34-emulated_targets/csaw18_x86_pt2/readme.md', 'Qemu - Emulated Targets - CSAW 2018 A tour of x86 pt 2'),
    ('modules/35-integer_exploitation/int_overflow_post/readme.md', 'Integer Exploitation - Vuln'),
    ('modules/35-integer_exploitation/puzzle/readme.md', 'Integer Exploitation - Puzzle'),
    ('modules/35-integer_exploitation/signed_unsigned/readme.md', 'Integer Exploitation - Signed - Unsigned Explanation'),
    ('modules/36-obfuscated_reversing/bkp16_unholy/Readme.md', 'Obfuscated Reversing - Bkp 2016 unholy'),
    ('modules/36-obfuscated_reversing/csaw15_wyvern/readme.md', 'Obfuscated Reversing - Csaw 2015 Wyvern'),
    ('modules/36-obfuscated_reversing/csaw17_prophecy/Readme.md', 'Obfuscated Reversing - Csaw 2017 Prophecy'),
    ('modules/37-fs_exploitation/swamp19_badfile/readme.md', 'FS Exploitation - bad_file'),
    ('modules/38-grab_bad/csaw18_doubletrouble/readme.md', 'Grab Bag - Csaw 2018 doubletrouble Pwn 200 (The Floating)'),
    ('modules/38-grab_bad/csaw19_gibberishCheck/readme.md', 'Grab Bag - Csaw 2019 Gibberish Check'),
    ('modules/38-grab_bad/hackim19_shop/readme.md', 'Grab Bag - hackIM Shop'),
    ('modules/38-grab_bad/uninit_vars/readme.md', 'Grab Bag - Uninitialized Variable Explanation'),
    ('modules/39-house_of_spirit/hacklu14_oreo/readme.md', 'House of Spirit - Hack.lu 2014 Oreo'),
    ('modules/39-house_of_spirit/house_spirit_exp/readme.md', 'House of Spirit Explanation'),
    ('modules/40-house_of_lore/house_lore_exp/readme.md', 'House of Lore'),
    ('modules/41-house_of_force/bkp16_cookbook/readme.md', 'House of Force - Boston Key Party 2016 Cookbook'),
    ('modules/41-house_of_force/house_force_exp/readme.md', 'House of Force Explanation'),
    ('modules/42-house_of_einherjar/house_einherjar_exp/readme.md', 'House of Einherjar Explanation'),
    ('modules/43-house_of_orange/house_orange_exp/Readme.md', 'House of Orange Explanation'),
    ('modules/44-more_tcache/csaw19_popping_caps0/readme.md', 'More tcache - popping caps 0'),
    ('modules/44-more_tcache/csaw19_popping_caps1/readme.md', 'More tcache - Popping Caps 1'),
    ('modules/45-automatic_exploit_generation/readme.md', 'Automatic Exploit Generation - Custom Tooling'),
    ('modules/next/readme.md', "What's Next?"),
    ('modules/references/readme.md', 'References - Resources'),
]

# patches a rule cannot express: (source path, old, new)
PATCHES = [
    # the course's only image, generated by the command above this sentence
    ("modules/22-movfuscation/swamp19_future/readme.md",
     "In this case I didn't find the graph to be too helpful.",
     "![graph.png](graph.png)\n\nIn this case I didn't find the graph to be too helpful."),
    # an unfilled placeholder the author left in the prose; as bare text the
    # viewer would take it for an HTML tag and show nothing
    ("modules/02-intro_tooling/gdb-gef/readme.md",
     "Check out this cheat sheet for more: <CHEATSHEET>",
     "Check out this cheat sheet for more: `<CHEATSHEET>`"),
]


def _readme(text):
    """Title first; the "UPDATED" notice above it becomes a callout under it."""
    m = re.match(r"\A# UPDATED\n(.*?)\n# Nightmare\n", text, re.S)
    if not m:
        return text
    note = "\n".join((">" + (" " + l if l.strip() else "")) for l in m.group(1).strip("\n").split("\n"))
    return "# Nightmare\n\n> [!NOTE] UPDATED\n" + note + "\n" + text[m.end():]


def _first_heading(text):
    for b in mdfix.blocks(text):
        if b[0] == "prose":
            for line in b[1]:
                m = mdfix.ATX.match(line)
                if m:
                    return re.sub(r"\s+", " ", m.group(2)).strip()
    return None


def plan(src, read):
    try:
        import mdnorm
    except Exception:  # pragma: no cover
        mdnorm = None
    heads = {}
    texts = {}
    for path, stem in CHAPTERS:
        t = read(os.path.join(src, path)).replace("\r\n", "\n")
        if path == "README.md":
            t = _readme(t)
        for p, old, new in PATCHES:
            if p == path:
                if old not in t:
                    raise SystemExit("nightmare patch no longer applies: " + path)
                t = t.replace(old, new, 1)
        texts[path] = t
        heads.setdefault((os.path.dirname(os.path.dirname(path)), _first_heading(t)), []).append(path)
    recs, stats = [], {}
    for i, (path, stem) in enumerate(CHAPTERS):
        t = texts[path]
        title = None
        shared = heads.get((os.path.dirname(os.path.dirname(path)), _first_heading(t)), [])
        if len(shared) > 1 and path != "README.md":
            title = stem.rsplit(" - ", 1)[-1]
        t = "\n".join(l.replace("\t", " ") if mdfix.ATX.match(l.replace("\t", " ")) and l.startswith("#")
                      else l for l in t.split("\n"))
        t = mdfix.fix_headings(t, title)
        t = mdfix.url_fences_to_lists(t)
        t = mdfix.label_fences(t, stats=stats)
        t = mdfix.lone_code_lines(t)
        t = mdfix.space_fences(t)
        t = mdfix.space_headings(t)
        if mdnorm is not None:
            t, _ = mdnorm.normalise(t)
        t = mdfix.squeeze_blank(t).strip("\n") + "\n"
        # trailing blanks: upstream ends many list items and sentences with
        # spaces; two of them would be a hard break that breaks nothing
        t = mdrepo_polish.squeeze(t)
        recs.append({"out": "%03d %s.md" % (i, stem), "title": stem, "src": path, "body": t})
    print("nightmare fence languages: %s" % ", ".join("%s=%d" % kv for kv in sorted(stats.items())))
    return recs
