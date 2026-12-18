# saxhshHW Helm chart

A megajánlott jegyes házi feladat keretében elkészített Kubernetes-alkalmazás Helm chartja.

## Előfeltételek

- Működő Kubernetes-klaszter
- Konfigurált kubectl
- Telepített Helm
- Metrics Server a HPA működéséhez

## Telepítés

A repository gyökérkönyvtárából:

```bash
helm upgrade --install webapp ./helm/webapp \
  --namespace saxhsh \
  --create-namespace
```

A telepítés a mellékelt szkripttel is elvégezhető:

```bash
./deploy.sh
```

## Konfiguráció

A chart paraméterei a `values.yaml` fájlban módosíthatók.

| Paraméter | Alapérték | Leírás |
| --- | --- | --- |
| `python.image.repository` | `ghcr.io/tomin2003/python-homework` | Python konténerkép |
| `python.image.tag` | `1.0` | Konténerkép verziója |
| `python.replicas` | 2 | Backend kezdeti replikaszáma, kizárólag telepítéskor |
| `python.service.port` | 8081 | Backend Service portja |
| `hpa.minReplicas` | 2 | Minimális replikaszám |
| `hpa.maxReplicas` | 5 | Maximális replikaszám |
| `hpa.targetCPUUtilizationPercentage` | 50 | CPU-kihasználtsági célérték (%) |
| `nginx.image` | `nginx:stable` | NGINX konténerkép |
| `nginx.replicas` | 1 | Frontend replikaszáma |
| `nginx.service.type` | NodePort | Frontend Service típusa |
| `nginx.service.nodePort` | 32011 | Külső elérési port |
| `loadGenerator.replicas` | 1 | Terhelésgenerátor replikaszáma |
| `loadGenerator.config.requestInterval` | 1 | Kérések közötti várakozás (s) |
| `loadGenerator.config.computeDuration` | 5 | Számítás időtartama (s) |
| `loadGenerator.config.concurrentRequests` | 3 | Párhuzamos kérések száma |

A telepítést követően a backend replikaszámát a HPA kezeli.

## Erőforráskorlátok

A CPU- és memóriaigények, illetve limitek a `values.yaml` fájl megfelelő `resources` szakaszaiban konfigurálhatók.

| Komponens | CPU request | CPU limit | Memória request | Memória limit |
| --- | --- | --- | --- | --- |
| Python backend | 100m | 500m | 128Mi | 256Mi |
| NGINX | 50m | 250m | 64Mi | 128Mi |
| Terhelésgenerátor | 50m | 200m | 64Mi | 128Mi |

## Frissítés

Példa a Python-alkalmazás verziójának módosítására:

```bash
helm upgrade webapp ./helm/webapp \
  --namespace saxhsh \
  --set python.image.tag=2.0
```

A ConfigMapből környezeti változóként vagy subPath használatával átadott konfiguráció módosítása esetén az érintett Deployment újraindítása szükséges.

## Ellenőrzés

```bash
helm lint ./helm/webapp
helm list -n saxhsh
helm status webapp -n saxhsh
kubectl get pods,svc,hpa,configmap -n saxhsh
```

## Eltávolítás

```bash
helm uninstall webapp -n saxhsh
```

A részletes megvalósítási dokumentáció és a tesztelési eredmények a repository [fő README.md fájljában](../../README.md) találhatók.
