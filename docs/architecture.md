# Architecture and security

## Network

| Where | What runs there |
|---|---|
| Public subnets | Only the NAT gateway |
| Private subnets | The nodes and the database, which have no public addresses |

Nodes reach the internet through the NAT gateway. Nothing on the internet can start a connection to
them.

## How the app gets its database password

No password is stored in Git, GitHub, Terraform or Kubernetes.

```mermaid
sequenceDiagram
    participant Pod
    participant STS as AWS STS
    participant SM as Secrets Manager
    participant RDS
    Pod->>STS: Token of service account notes/notes-api
    STS-->>Pod: Temporary AWS keys
    Pod->>SM: Read the database secret
    SM-->>Pod: User name and password
    Pod->>RDS: Connect with TLS
```

The first exchange is called IRSA (IAM Roles for Service Accounts). RDS replaces the password every 7
days, so the app reads it for each new connection instead of keeping it.

## Who can do what

| Who | AWS | Kubernetes |
|---|---|---|
| App | Read one secret | Nothing |
| Pipeline | Push to one ECR repository, look up the cluster | Edit the `notes` namespace |
| Nodes | Standard EKS node permissions | Standard node permissions |
| You, who ran Terraform | Your own permissions | Administrator |

The pipeline's AWS role accepts only one repository and one branch. A pull request cannot use it.

## Limits on each pod

| Setting | Effect |
|---|---|
| Runs as user 10001, no added privileges | A break-in does not give root |
| Read-only files, except `/tmp` | An attacker cannot replace the code |
| `restricted` on the namespace | Kubernetes rejects pods that ignore the two rules above |
| NetworkPolicy | Blocks all traffic except DNS, the database and HTTPS to AWS |
| Memory limit | A leak restarts one pod instead of harming the node |

There is no CPU limit, because it would slow the app down even when the node is idle. The CPU
*request* reserves its share, and the autoscaler measures against it.

## Staying available

| Setting | Effect |
|---|---|
| Autoscaler | 2 to 5 pods, aiming for 70% of the requested CPU |
| `maxUnavailable: 0` | An old pod stops only after its replacement is ready |
| Readiness checks the database, liveness does not | A database problem stops traffic but does not restart every pod |
| `preStop` pause | The pod finishes its requests before it exits |
| PodDisruptionBudget | One pod stays up while nodes are replaced |

## Why it is built this way

| Choice | Reason |
|---|---|
| Terraform resources, not ready-made modules | Every part is visible and can be explained |
| Kustomize, not Helm | Two environments with small differences do not need templates |
| Port-forward, not a load balancer | The API has no login, and a load balancer costs about $20 per month |
| Same manifests in kind and EKS | Most mistakes show up for free before anything reaches AWS |
