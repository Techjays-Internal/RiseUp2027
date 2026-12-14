# Linux kernel: creator, first release, license

**Summary:** Linus Torvalds created the Linux kernel. It was first released in 1991. It is licensed under GPL version 2 only, with a syscall exception.

- **Creator:** Linus Torvalds, then a computer science student at the University of Helsinki, began the project in 1991 [1][3]. He announced it on comp.os.minix on 25 August 1991 [1][3].
- **First release:** 1991. Version 0.01 went on the FUNET FTP server on 17 September 1991. The first "official" version, 0.02, was announced on 5 October 1991 [1].
- **License:**
  - The kernel is provided under the GNU General Public License version 2 only (GPL-2.0). It carries an explicit "Linux-syscall-note" exception [2].
  - The exception means user programs that talk to the kernel through normal system calls are not covered by the GPL [2][4].
  - Torvalds' own note says that v2 is the only valid GPL version for the kernel (not v3) unless stated otherwise [4].
  - Some individual files use other GPL-compatible licenses [2].

**Nuance:** The first releases did not use the GPL. They used Torvalds' own license, which barred distributing the kernel for a fee. He switched to GPLv2 with version 0.12, in January 1992, and the GPL took effect on 1 February 1992 [1][3].

**Date caveat:** Sources give either 25 August 1991 (announcement), 17 September 1991 (0.01) or 5 October 1991 (0.02) as the "release". All three are in 1991.

## Sources

1. [Linux kernel - Wikipedia](https://en.wikipedia.org/wiki/Linux_kernel)
2. [Linux kernel licensing rules (kernel.org)](https://www.kernel.org/doc/html/v4.17/process/license-rules.html)
3. [History of Linux - Wikipedia](https://en.wikipedia.org/wiki/History_of_Linux)
4. [Linux Syscall Note (SPDX)](https://spdx.org/licenses/Linux-syscall-note.html)
