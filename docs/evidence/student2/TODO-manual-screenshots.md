# Screenshots I still have to take myself

The repo is private, so a headless browser cannot open these pages. Save them
in this folder with these names.

1. `13-github-pr-page.png`: https://github.com/Hania-Ziane/QR_Ticketing_DevOps/pull/3
   (Conversation tab: title, "AyaHA20 wants to merge ... into dev", and after the
   merge the purple "Merged" label).
2. `14-github-pr-files.png`: the "Files changed" tab of the same PR, scrolled to
   db/init/01-schema.sql.
3. `15-github-commits.png`: https://github.com/Hania-Ziane/QR_Ticketing_DevOps/commits/dev
   showing my commits with my avatar (AyaHA20).
4. Only if we get a cluster (k3d on someone's laptop): `16-kubectl-db.png` with
   `kubectl get pvc,pods,svc -l app=postgres`, and `17-pod-recovery.png` with
   `kubectl delete pod -l app=postgres` then `kubectl get pods -w` and a `\dt`
   showing the data is still there.
