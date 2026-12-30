# Phase 5: release and cutover

Needs the owner: registry settings in `.env`, Portainer and Restruo access, Kuma push URLs.

- [x] Current remote: a git checkout run with the Docker CLI; stop it before creating the stack (DEPLOYMENT.md)
- [x] Owner: confirm the old remote does not redeploy itself when `develop` is pushed
- [x] `./release` for the first version (pushes the image, `release` branch, tag and GitHub release)
- [x] Create the Portainer stack from `refs/heads/release`, with an absolute `DATA_DIR` and the variables from `.env.example`
- [x] Check the data and arrows on `/status/`
- [x] Served at a new address; the old one is retired. Delete the old checkout after a few days
- [x] Restruo picks the stack up by itself
- [x] Add the Kuma monitors and run the test pushes
- [ ] Cut a small patch release and confirm Restruo rolls it out

**Unknown:** no local project documents Restruo's settings, so compare with Trainyard's entry there first.

**Done when:** a patch release reaches the remote through Restruo and a scheduled price update has run there.
