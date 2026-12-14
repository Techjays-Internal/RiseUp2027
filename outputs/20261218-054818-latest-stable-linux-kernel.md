# Latest stable Linux kernel

**Answer: Linux 7.3 is the latest stable mainline series (released 18 Oct 2026). The newest point release I found is 7.3.9 (14 Dec 2026), as of 18 Dec 2026.**

- Wikipedia lists 7.3 as the most recent stable release, dated 18 October 2026, with 7.3.9 as its last release. It also shows 7.4 in release-candidate stage (7.4-rc6), which is not stable yet [2].
- TecAdmin, which takes its data from endoflife.date, gives the same: 7.3, released 18 Oct 2026, latest update 7.3.9 on 14 Dec 2026. Per the same source, 7.2 reached end of life on 1 Nov 2026 [3].
- kernel.org's releases page explains that each mainline release counts as "stable" until the next one. Its longterm table lists 6.18, 6.12, 6.6 and 6.1 [1]. The page content I fetched did not show the current mainline/stable version number, so I took 7.3 from the two secondary sources.
- If you want a longterm kernel, the newest LTS is 6.18, projected EOL Dec 2028 [1][3].

Caveat: point-release numbers change roughly weekly. Check kernel.org for the current one. Wikipedia and TecAdmin are secondary sources. Wikipedia's table is also inconsistent for older branches, for example showing 6.12.118 where TecAdmin shows 6.12.122.

## Sources

1. [Active kernel releases - kernel.org](https://www.kernel.org/releases.html)
2. [Linux kernel version history - Wikipedia](https://en.wikipedia.org/wiki/Linux_kernel_version_history)
3. [Linux kernel Latest Version (7.3): Releases & EOL Dates - TecAdmin](https://tecadmin.net/software/linux/)
