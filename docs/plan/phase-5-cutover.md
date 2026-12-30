# Phase 5: release and cutover

Needs the owner: registry settings in `.env`, Portainer and Restruo access, Kuma push URLs.

- [x] Current remote: a git checkout run with the Docker CLI; stop it before creating the stack (DEPLOYMENT.md)
- [x] Owner: confirm the old remote does not redeploy itself when `develop` is pushed
- [ ] `./release` for the first version (pushes the image, `release` branch, tag and GitHub release)
- [ ] Create the Portainer stack from `refs/heads/release`, with an absolute `DATA_DIR` and the variables from `.env.example`
- [ ] Check the data and arrows on `/status/`
- [ ] Check the current address reaches it (same port, so the proxy is unchanged); keep the old checkout for rollback
- [ ] Add the stack to Restruo, matching Trainyard's entry
- [ ] Add the Kuma monitors and run the test pushes
- [ ] Cut a small patch release and confirm Restruo rolls it out

**Unknown:** no local project documents Restruo's settings, so compare with Trainyard's entry there first.

**Done when:** a patch release reaches the remote through Restruo and a scheduled price update has run there.
