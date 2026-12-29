# Day 25 · Local runtime

Use Docker Desktop and the existing .factory/kubeconfig. Run make factory-images,
factory-kind-load, factory-k8s-deploy, factory-k8s-status and factory-k8s-verify
in order. The build records the Git base, source and UI content hash, image
manifest and timestamp in .factory/day24/image.json. Verification compares
Docker's manifest and config to the node's CRI config and the running digest.
Use make factory-k8s-dashboard for http://127.0.0.1:18080.

make staging-preflight reads the cluster UID. make staging-rollback-demo needs
an unused rollout-demo name and explicit authorization for each exact digest.
Check the target before entering it. make staging-verify checks the last
verified release. Do not replay uncertain dispatches. Inspect actual pods,
the stored manifest and release_operations first. This exercise cannot authorize
a music build or deploy. Rollback changes only the workload and requires
database compatibility.
