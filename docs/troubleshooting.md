# Troubleshooting

Start with these three commands. They explain most problems:

```
kubectl -n notes get pods
kubectl -n notes describe pod POD_NAME
kubectl -n notes get events --sort-by=.lastTimestamp
```

## CrashLoopBackOff

The container starts, fails, and Kubernetes waits longer before each retry. Read the output of the
attempt that failed:

```
kubectl -n notes logs POD_NAME -c init-db --previous
kubectl -n notes logs POD_NAME -c api --previous
```

| You see | Cause |
|---|---|
| `Init:CrashLoopBackOff` | The table could not be created. See [Database](#database-connection) |
| `KeyError: 'DB_HOST'` | The ConfigMap lacks a value. Check `platform.env` |
| `OOMKilled` in `describe` | The pod went over its memory limit |
| `Liveness probe failed` in `describe` | The process hangs or starts too slowly |

## ImagePullBackOff

The node cannot download the image. `describe` shows the exact reason.

| You see | What to do |
|---|---|
| `not found` | The tag is not in the registry. List tags with `aws ecr list-images --repository-name eks-platform/notes-api` |
| `not-deployed-yet:none` | The overlay was applied by hand before the first pipeline run |
| `403` or `no basic auth credentials` | The node role lacks `AmazonEC2ContainerRegistryPullOnly`. Run `terraform apply` |
| `i/o timeout` | Nodes cannot reach the internet. Check the NAT gateway and the private route table |
| In kind: `notes-api:local` fails | Run `kind load docker-image notes-api:local --name notes` |

## IAM and IRSA

First check that EKS gave the pod its role. You should see `AWS_ROLE_ARN` and
`AWS_WEB_IDENTITY_TOKEN_FILE`:

```
kubectl -n notes exec deployment/notes-api -c api -- env
kubectl -n notes get serviceaccount notes-api -o yaml
```

| You see | Cause |
|---|---|
| Neither variable | The service account has no role annotation, or the pod is older than it. Run `kubectl -n notes rollout restart deployment/notes-api` |
| `Not authorized to perform sts:AssumeRoleWithWebIdentity` in the pod | The role trusts a different namespace, service account or cluster. This happens after recreating the cluster: update `platform.env` |
| `AccessDeniedException` for `GetSecretValue` | `DB_SECRET_ARN` is not the secret the role may read. Update `platform.env` |
| The same `sts` error in **GitHub Actions** | `github_subject` does not match. Check the two formats in the README, and that the push was to `main` |
| `Unauthorized` or `Forbidden` from `kubectl` | Your role has no EKS access entry. Only the one that ran Terraform and the pipeline have access |

## Database connection

Pods that run but are `0/1` ready usually cannot reach the database. The API logs the reason:

```
kubectl -n notes logs deployment/notes-api -c api
```

| You see | Cause |
|---|---|
| `timed out` | The network blocks it. Check the database security group, and that `vpc_cidr` matches [networkpolicy.yaml](../k8s/overlays/eks/networkpolicy.yaml) |
| `Name or service not known` | `DB_HOST` is wrong, or DNS is down: `kubectl -n kube-system get pods -l k8s-app=kube-dns` |
| `Access denied for user` | In kind, `db.env` changed after MySQL first started. Delete the namespace and deploy again, which **deletes the notes** |
| `require_secure_transport` or `certificate verify failed` | `DB_SSL_CA` is missing or wrong |

To test only the network, from inside a pod:

```
kubectl -n notes exec deployment/notes-api -c api -- python -c "import os, socket; socket.create_connection((os.environ['DB_HOST'], 3306), 5); print('open')"
```

## Autoscaler shows `<unknown>`

It has no CPU numbers. On EKS, check `kubectl -n kube-system get deployment metrics-server`. In kind
this is expected, because metrics-server is not installed.
