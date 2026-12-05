# 004: Only the tool layer reaches the internet

| | |
| --- | --- |
| Status | Accepted |
| Owner | Ali Ajmal |
| Context | Scouts and agents read pages written by strangers, and agents hold prompts that could be steered by injected text. API keys must not reach every pod. Guide section 9.3 asks that only M5 has a route out. |
| Options | (1) every pod may reach the internet; (2) an egress proxy pod used by convention; (3) default-deny egress for the namespace, DNS and in-namespace traffic allowed, internet allowed only for pods labelled `app: tools`, on minikube with Calico so the policy is enforced. |
| Decision | Option 3 (`k8s/90-networkpolicy.yaml`). The UI pod may reach the gateway only. API keys are mounted only into the tools pod. |
| Why | A scout, scorer or agent cannot fetch anything except through M5, which applies the allow-list, robots.txt, rate limits and the sanitiser. `scripts/netpol_test.sh` shows the verdict pod failing to reach api.github.com and the tools pod succeeding. The default minikube network plugin does not enforce NetworkPolicy, so Calico is required. |
| Cost | Calico takes more memory on minikube. Every new outside call has to be added to M5, and a pod needing a new route needs a new policy. |
| AI use | Drafted by AI (Claude); tested by us with `scripts/netpol_test.sh`. |
