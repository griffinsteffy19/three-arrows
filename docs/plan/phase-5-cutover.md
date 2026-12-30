# Phase 5: release and cutover

Needs the owner: registry settings in `.env`, Portainer and Restruo access, Kuma push URLs.

- [ ] Find out how the current remote container is deployed, and back up its database
- [ ] Owner: confirm the old remote does not redeploy itself when `develop` is pushed
- [ ] `./release` for the first version (pushes the image, `release` branch, tag and GitHub release)
- [ ] Create the Portainer stack from `refs/heads/release`, with an absolute `DATA_DIR` and the variables from `.env.example`
- [ ] Start it on a spare port next to the old app; check the data and arrows
- [ ] Point the current address at it, then stop the old container (keep it for rollback)
- [ ] Add the stack to Restruo, matching Trainyard's entry
- [ ] Add the Kuma monitors and run the test pushes
- [ ] Cut a small patch release and confirm Restruo rolls it out

**Unknown:** no local project documents Restruo's settings, so compare with Trainyard's entry there first.

**Done when:** a patch release reaches the remote through Restruo and a scheduled price update has run there.
