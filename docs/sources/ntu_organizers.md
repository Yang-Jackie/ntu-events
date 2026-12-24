# NTU organizer catalog

The reviewed seed lives in
[`apps/backend/organizers/catalog.json`](../../apps/backend/organizers/catalog.json).
The organizer migration loads it into PostgreSQL. In Django Admin, open
**Organizers → Organizers** to inspect the records and aliases. Each catalog
entry has a stable code and a public source URL.

## Coverage and evidence

The December 2026 seed combines the
[NTU academic directory](https://www.ntu.edu.sg/footer/a-z-directory),
[research directory](https://www.ntu.edu.sg/research/research-capabilities/research-institutes-centres),
[NTUSU Student Experience Fair roster](https://www.ntususg.org/welcome-week),
[hall councils](https://www.ntu.edu.sg/life-at-ntu/student-life/find-your-tribe/residential-experience/hall-council),
and school-specific club listings. It includes all 23 hall councils. NTU's
public [club sign-up page](https://sphere.ntu.edu.sg/club_signup?view=all) lists
the registered student groups. Club coverage is still partial: the seed leaves
out most graduate clubs, sports teams, NIE clubs, and welfare projects on that
page until a source mentions them. Annual fair listings establish group
identity. Each Event needs its own evidence for the participant's role. The
[draft attribution policy](../TECHNICAL_SPECIFICATION.md#model-led-attribution-for-drafts)
explains how the model uses that evidence to attribute an event or interpret a
correction.

Saved Telegram announcements helped identify recurring organizers such as the
[SCDS Club](https://ntuscds.com/) and
[MLDA@EEE](https://www.ntu.edu.sg/eee/student-life/mlda). The checked-in file
stores public sources for those identities. It does not contain the original
messages or personal contacts.

External entries can include groups with useful, explicit event roles, such as
hosts, sponsors, partners, and team coordinators. Review the public evidence for
the group's identity and role before adding it to the catalog. Existing
examples include the
[Nanyang Blockchain Conference](https://www.ntu.edu.sg/cctf/news-events/news/detail/nanyang-blockchain-conference-2026)
or the
[JOIM Singapore Conference](https://www.ntu.edu.sg/business/news-events/events/detail/2026/11/23/default-calendar/joim-conference-singapore).
The seed also includes the agencies, companies, and cybersecurity communities
that ingested announcements named as sponsors, hosts, or partners.
External coverage grows as new events provide evidence of these roles.

## Maintain the seed

Add the reviewed name, stable code, organization type, and evidence URL to the
catalog. Add aliases for documented variants and keep codes consistent across
renames. Use the existing source key if the entry is supported by a page
already in the file.

```sh
corepack pnpm organizers:sync
```

Sync keeps the same database ID for each catalog code. It can adopt a single
compatible existing row with the same name, preserving its Event and Source
links. Conflicting records stop the sync and require manual inspection. Sync
adds catalog aliases and preserves additional aliases and unrelated organizers
entered in Admin. Processing an event cannot add a registry entry.
