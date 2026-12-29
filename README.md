# EKS Platform

[![CI/CD](https://github.com/vyrpg143-star/eks-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/vyrpg143-star/eks-platform/actions/workflows/ci.yml)

A small notes API, and everything needed to run it on AWS: the network, a Kubernetes cluster, a
database, and a pipeline that tests and deploys it. It also runs on your own computer for free.

The API is deliberately simple. The project is about the platform around it.

## Contents

- [Tools used](#tools-used)
- [How it works](#how-it-works)
- [Run it on your computer](#run-it-on-your-computer)
- [Run it on AWS](#run-it-on-aws)
- [Remove everything from AWS](#remove-everything-from-aws)
- [Pipeline](#pipeline)
- [Run the tests](#run-the-tests)
- [Project files](#project-files)
- [Known limits](#known-limits)
- [Related projects](#related-projects)

More detail: [Architecture and security](docs/architecture.md) · [Troubleshooting](docs/troubleshooting.md)

## Tools used

| Area | Tool |
|---|---|
| App | Python 3.12, Flask, Gunicorn, SQLAlchemy |
| Infrastructure | Terraform |
| AWS | VPC, EKS, RDS MySQL, ECR, IAM, Secrets Manager |
| Kubernetes | Kustomize, kind for local clusters |
| CI/CD | GitHub Actions, signed in to AWS with OIDC |
| Quality and security | pytest, Ruff, Grype |

## How it works

```mermaid
flowchart LR
    GitHub[GitHub Actions] -->|image| ECR
    GitHub -->|deploy| EKS
    subgraph VPC
        subgraph EKS
            Pods[notes-api: 2 to 5 pods]
        end
        Pods -->|TLS| RDS[(RDS MySQL)]
    end
    ECR --> Pods
    Pods -->|password| Secrets[Secrets Manager]
```

| Address | Purpose |
|---|---|
| `GET /notes` | The 100 newest notes |
| `POST /notes` | Adds a note, for example `{"text": "hello"}` |
| `GET /healthz` | Is the process running? If not, Kubernetes restarts it |
| `GET /readyz` | Can it reach the database? If not, it gets no traffic |
| `GET /metrics` | Request counts and times for Prometheus |

## Run it on your computer

You need [Docker](https://www.docker.com/products/docker-desktop/),
[kind](https://kind.sigs.k8s.io/) and [kubectl](https://kubernetes.io/docs/tasks/tools/). Use Git
Bash on Windows.

1. Get the code, create a cluster and load the image into it:

   ```
   git clone https://github.com/vyrpg143-star/eks-platform.git
   cd eks-platform
   docker build -t notes-api:local .
   kind create cluster --name notes --config k8s/kind.yaml
   kind load docker-image notes-api:local --name notes
   ```

2. Make a database password and deploy:

   ```
   echo "DB_PASSWORD=$(openssl rand -hex 16)" > k8s/overlays/local/db.env
   kubectl apply -f k8s/namespace.yaml
   kubectl apply -k k8s/overlays/local
   kubectl -n notes rollout status deployment/notes-api
   ```

3. Open a connection, then use a second terminal to try it:

   ```
   kubectl -n notes port-forward service/notes-api 8080:80
   ```

   ```
   curl --json '{"text": "hello"}' http://localhost:8080/notes
   curl http://localhost:8080/notes
   ```

4. Delete the cluster:

   ```
   kind delete cluster --name notes
   ```

## Run it on AWS

> **This costs money from the moment you create it.** About $0.22 per hour, or $160 per month. Remove
> it when you finish.

| Part | About, per month |
|---|---|
| EKS cluster | $73 |
| NAT gateway | $33, plus traffic |
| 2 nodes (`t3.small`) with disks | $34 |
| RDS (`db.t4g.micro`) with storage | $14 |
| Public address, secret, images | $5 |

These are us-east-1 list prices without tax. Check them with the
[AWS calculator](https://calculator.aws/), and set a budget alert first.

You need Terraform 1.10 or newer, the AWS CLI, and a login that can create all of this.

1. Fork this repository, clone your fork, then find out how GitHub identifies it. Repositories created after
   15 July 2026 use the first format, and older ones use the second:

   ```
   gh api repos/OWNER/REPO --jq '"repo:\(.owner.login)@\(.owner.id)/\(.name)@\(.id):ref:refs/heads/main"'
   repo:OWNER/REPO:ref:refs/heads/main
   ```

2. Create `infra/terraform/terraform.tfvars` with that value:

   ```
   github_subject = "repo:..."
   ```

   If the account already has GitHub as an identity provider, also add
   `create_github_provider = false`.

3. Create everything. This takes about 20 minutes.

   ```
   cd infra/terraform
   terraform init
   terraform apply
   terraform output -raw platform_env > ../../k8s/overlays/eks/platform.env
   terraform output github_variables
   cd ../..
   ```

4. Create the namespace. The pipeline is not allowed to do this itself.

   ```
   aws eks update-kubeconfig --name eks-platform --region us-east-1
   kubectl apply -f k8s/namespace.yaml
   ```

5. On GitHub, open **Settings → Secrets and variables → Actions → Variables** and add the four values
   that `github_variables` printed.

6. Commit `platform.env` and push to `main`. It holds names and addresses, including your AWS account
   ID, but no passwords. The pipeline then deploys the app.

7. Try it with the same `port-forward` command as above.

**Terraform state** is a file on your computer by default. If you lose it, Terraform can no longer
remove what it created. [backend.tf.example](infra/terraform/backend.tf.example) shows how to keep it
in S3 instead.

## Remove everything from AWS

This **deletes the database and every note in it**, with no final backup.

1. Delete the `AWS_DEPLOY_ROLE` variable on GitHub, so that pushes stop deploying.
2. Remove the infrastructure:

   ```
   cd infra/terraform
   terraform destroy
   ```

3. Check that nothing is left. Both lists should be empty:

   ```
   aws eks list-clusters --region us-east-1
   aws ec2 describe-nat-gateways --region us-east-1 --filter Name=state,Values=available --query NatGateways[].NatGatewayId
   ```

If `destroy` stops with an error, run it again. Nothing in Kubernetes creates AWS load balancers or
disks here, which is the usual reason a VPC cannot be deleted.

## Pipeline

```mermaid
flowchart LR
    Push --> Test[Lint and tests] --> Kind[Scan, then run in a kind cluster] --> ECR[Push to ECR]
    Push --> TF[Check Terraform] --> ECR
    ECR --> Deploy[Deploy to EKS] --> Check[Wait for healthy pods] --> Record[Record version in Git]
    Check -->|fails| Undo[Go back]
```

- Pull requests run every check but never deploy.
- The image that is deployed is the same one that was tested and scanned.
- The image tag is the commit ID, and ECR does not allow a tag to be overwritten.
- The deploy job is skipped until the GitHub variables exist, so the checks pass with no cluster.

The pipeline pushes changes to the cluster and then records them in Git. That is not full GitOps,
where a tool such as Argo CD runs in the cluster and pulls changes from Git. It would be the next step.

## Run the tests

No Docker, cluster or AWS account needed:

```
pip install -r requirements-dev.txt
ruff check .
pytest
cd infra/terraform
terraform init -backend=false
terraform validate
terraform test
```

## Project files

```text
├── app/                     API, database access and table creation
├── tests/                   Automated tests
├── k8s/
│   ├── base/                What every environment shares
│   ├── overlays/local/      Adds MySQL in a pod
│   ├── overlays/eks/        Adds RDS and the AWS role
│   ├── namespace.yaml       Applied once by an administrator
│   └── kind.yaml            Local cluster
├── infra/terraform/         AWS infrastructure
├── docs/                    Architecture and troubleshooting
├── .github/workflows/ci.yml Pipeline
└── Dockerfile               How the image is built
```

## Known limits

- The API has no login, so it is not open to the internet.
- There is one NAT gateway and a single-zone database, to save money. Either can go down with its zone.
- The app uses the database's main user. A real system would give it a user with fewer rights.
- `init_db` creates the table but cannot change it later. A real system would use a tool like Alembic.
- Metrics are ready for Prometheus, but Prometheus itself is not installed.
- In kind, the autoscaler keeps 2 pods but cannot see CPU use, because metrics-server is not installed.

## Related projects

| Project | What it shows |
|---|---|
| [AWS FinOps Auditor](https://github.com/vyrpg143-star/aws-finops-auditor) | Python automation on AWS: finds resources that cost money for nothing |
| [Uptime Monitor](https://github.com/vyrpg143-star/uptime-monitor) | Docker Compose, MySQL and a build, test, scan and publish pipeline |
