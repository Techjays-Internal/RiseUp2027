# Who created Linux, when it was first released, and its kernel license

**Short answer:** Linus Torvalds created Linux. The first release was in **1991**. The kernel is licensed under the **GNU General Public License version 2 (GPL-2.0)**, with an explicit syscall exception.

**Creator.** Linux was created by Linus Torvalds, a computer science student at the University of Helsinki, as a side project inspired by UNIX [1]. On 25 August 1991 he posted to comp.os.minix that he was doing a "free operating system (just a hobby, won't be big and professional like gnu)" [1].

**First release (1991).** Version 0.01 was put on an FTP server on 17 September 1991, but it was not yet executable because it still needed Minix to compile and test [1]. Torvalds announced the first "official" version, 0.02, on 5 October 1991 [1]. The Linux Foundation marks 5 October as the day he released the first kernel [2]. Version 0.01 had about 10,239 lines of code [2]. So "1991" is correct, though the exact date depends on whether you count the 0.01 upload or the 0.02 announcement.

**License.** The kernel's own licensing documentation says the Linux kernel "is provided under the terms of the GNU General Public License version 2 only (GPL-2.0)... with an explicit syscall exception described in LICENSES/exceptions/Linux-syscall-note, as described in the COPYING file" [3]. Individual files may carry other GPL-compatible or permissive licenses [3]. Wikipedia lists the license as GPL-2.0-only with Linux-syscall-note [1]. Torvalds adopted GPLv2 with version 0.12 in January 1992, replacing his earlier self-drafted license, which did not permit commercial redistribution [1].

**Conflicts or caveats:** None on the core facts. The only nuance is the release date, noted above. The license is "GPLv2 only", not "GPLv2 or later", per the kernel documentation [3].

**Sources:** [1] Wikipedia, "Linux kernel"; [2] Linux Foundation blog; [3] kernel.org, "Linux kernel licensing rules".

## Sources

1. [Linux kernel - Wikipedia](https://en.wikipedia.org/wiki/Linux_kernel)
2. [Anniversary of First Linux Kernel Release: A Look at Collaborative Value (Linux Foundation)](https://www.linuxfoundation.org/blog/blog/anniversary-of-first-linux-kernel-release-a-look-at-collaborative-value)
3. [Linux kernel licensing rules (kernel.org)](https://www.kernel.org/doc/html/latest/process/license-rules.html)
