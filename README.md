# Konténeralapú felhőplatformok - Megajánlott jegyes házi feladat

**Neptun-kód:** SAXHSH

## 1. Alkalmazás áttekintése

A házi feladat célja egy kétszintű webalkalmazás megvalósítása és K8s klaszteren történő futtatása. A feladat során bemutatom a konténerizációt, a komponensek közötti kommunikációt, az erőforrások kezelését, az automatikus skálázást, a Podok helyreállítását, illetve a Helm segítségével történő telepítést és frissítést.

Az alkalmazás három komponensből áll:

- **NGINX frontend:** hivatalos NGINX konténer image, ami egy statikus HTML-oldalt szolgál ki, és reverse proxyként továbbítja az API-kéréseket a backendnek.
- **Python backend:** Flask-alapú HTTP API, ami JSON-válaszokat ad és CPU-igényes számításokat végez.
- **Terhelésgenerátor:** a backenddel azonos konténer imaget használó, különálló alkalmazás, ami párhuzamos HTTP-kérésekkel terheli a backendet.

A feladat megoldását a december 18-án indított új klaszteren folytatom, mivel a korábbi klaszter worker node-jain a CPU requestek foglaltsága elérte a 99%-ot. A munkát a saját Neptun-kódom szerinti `saxhsh` névtérben végzem.

### HTTP-végpontok

| Végpont | Funkció |
| --- | --- |
| `/` | HTML-oldal kiszolgálása |
| `/api/message` | Üdvözlőüzenet JSON-formátumban |
| `/api/info` | A backend példány hostneve és az alkalmazás verziója |
| `/api/compute?seconds=5` | CPU-igényes számítás, legfeljebb 15 másodperces időtartammal |
| `/health` | Állapotellenőrzés, működő alkalmazás esetén HTTP 200 |

## 2. Architektúra

```mermaid
flowchart TD
    C["Böngésző / HTTP-kliens"] --> NP
    subgraph NS["saxhsh"]
        NP["nginx-frontend Service (NodePort)"] --> N["NGINX frontend (1 replica)"]
        NC["NGINX ConfigMap"] -.-> N
        N --> S["python-backend Service (ClusterIP)"]
        L["Terhelésgenerátor (1 replica)"] --> S
        LC["load-generator-config ConfigMap"] -.-> L
        S --> P["Python backend (2–5 replica)"]
        H["HPA (50% CPU-célérték)"] -.-> P
    end
```

A külső HTTP forgalom az NGINX NodePort Service-en keresztül érkezik a frontendhez. Az NGINX a backend ClusterIP Service DNS-nevét használja a kérések továbbításához. Ezt a Service-t éri el közvetlenül a terhelésgenerátor is.

A backend kezdetben két replikával fut, amelyek számát a Horizontal Pod Autoscaler a terhelés függvényében kettő és öt között szabályozza. Az NGINX és a terhelésgenerátor 1-1 replikával indul.

| Beállítás | Érték |
| --- | --- |
| Kubernetes-névtér | saxhsh |
| Backend Service portja (RandomPort-1) | 8081 |
| Frontend NodePort (RandomPort-2) | 32011 |
| Backend konténerportja | 5000 |
| NGINX konténerportja | 80 |
| Helm release neve | `webapp` |

## 3. Docker-konténer image készítése

A Python alkalmazás hivatalos Python alap imageből épül fel. A Dockerfile telepíti a szükséges függőségeket, bemásolja a forráskódot és az alkalmazás indításához szükséges beállításokat tartalmazza.

A backend és a terhelésgenerátor azonos konténer imaget használ. Az eltérő működést az `APP_MODE` környezeti változó határozza meg:

| `APP_MODE` | Funkció |
| --- | --- |
| `server` | A Flask HTTP-kiszolgáló futtatása az 5000-es porton |
| `load-generator` | HTTP-kérések folyamatos generálása a backend felé |

Az NGINX komponenshez nem szükséges egyedi konténer imaget építeni, mivel a HTML-tartalom és a reverse proxy konfigurációja ConfigMapből kerül a konténerbe.

### Build és közzététel

A Python konténer image elkészítése:

```bash
docker build -t python-homework:1.0 ./python-app
```

A konténert a GitHub Container Registry-ben teszem közzé, így a GitHub repository-hoz is hozzá lehet rendelni.

```bash
docker login ghcr.io -u tomin2003

docker tag python-homework:1.0 \
  ghcr.io/tomin2003/python-homework:1.0

docker push ghcr.io/tomin2003/python-homework:1.0
```
Az image publikus, így a K8s klaszter külön hitelesítés nélkül is le tudja tölteni.

## 4. Kubernetes-telepítés YAML-manifesztekkel

A Helm chart elkészítése előtt az alkalmazást önálló YAML-manifesztekkel telepítjük és ellenőrizzük.

| Manifeszt | Kubernetes-erőforrás |
| --- | --- |
| `python-deployment.yaml` | Python backend Deployment |
| `python-service.yaml` | Python backend ClusterIP Service |
| `python-hpa.yaml` | Python backend HPA |
| `nginx-deployment.yaml` | NGINX frontend Deployment |
| `nginx-service.yaml` | NGINX frontend NodePort Service |
| `nginx-configmap.yaml` | NGINX konfigurációja és HTML-tartalma |
| `load-generator-deployment.yaml` | Terhelésgenerátor Deployment |
| `load-generator-configmap.yaml` | Terhelésgenerátor konfigurációja |

A backend rendelkezik readiness és liveness probe-bal, mindkettő a `/health` végpontot használja. A readiness probe azt vizsgálja, hogy a Pod képes-e forgalmat fogadni, a liveness probe pedig tartós működési hiba esetén a konténer újraindítását kezdeményezheti.

A már létező saxhsh névtérben a telepítés a repository gyökeréből:

```bash
kubectl apply -f k8s/ -n "saxhsh"
kubectl get all -n "saxhsh"
```

### A frontend elérése SSH tunnelen keresztül

A klaszter node-jai közvetlenül nem érhetők el a lokális gépről, ezért a jump hoston keresztül SSH port forwardingot használok:

```bash
ssh -i ./kulcs.pem -N -L 127.0.0.1:8088:10.254.2.85:32011 kube@130.127.132.205
```

A tunnel a lokális gép 8088-as portját a Kubernetes node 32011-es NodePortjára továbbítja.

A frontend a tunnel fennállása alatt a böngészőből az alábbi címen érhető el:

http://localhost:8088

## 5. Terhelésgenerálás

A terhelésgenerátor ismétlődően HTTP-kéréseket küld a Python backend `/api/compute` végpontjára. Egy kéréscsoporton belül több párhuzamos kérés is indítható. A kéréscsoport befejeződése után a generátor várakozik, majd megismétli a folyamatot. A válaszokat és a kommunikációs hibákat naplózza.

A működési paramétereket a `load-generator-config` ConfigMap biztosítja:

| Paraméter | Alapérték | Jelentés |
| --- | --- | --- |
| `BACKEND_URL` | `http://python-backend:8081` | Backend Service címe |
| `REQUEST_INTERVAL` | 1 | Kéréscsoportok közötti várakozás (s) |
| `COMPUTE_DURATION` | 5 | Egy számítás időtartama (s) |
| `CONCURRENT_REQUESTS` | 3 | Párhuzamos kérések száma |

A ConfigMapből környezeti változóként átadott értékek nem frissülnek automatikusan a már futó konténerben, ezért módosítás esetén új Podot kell létrehozni, például a Deployment újraindításával:

```bash
kubectl apply -f k8s/load-generator-configmap.yaml -n "saxhsh"
kubectl rollout restart deployment/python-load-generator -n "saxhsh"
kubectl logs deployment/python-load-generator -n "saxhsh" --tail=20
```

### Terhelési kísérletek

| Profil | Várt hatás | Tényleges beállítások és eredmény |
| --- | --- | --- |
| Alacsony | Alacsony CPU-kihasználtság | 10 s intervallum, 0,1 s számítás, 1 párhuzamos kérés. HPA: 4%, 2 replika. |
| Közepes | Növekvő CPU-kihasználtság | 1 s intervallum, 5 s számítás, 3 párhuzamos kérés. HPA: 158%, 5 replika. |
| Magas | Jelentős CPU-terhelés, felskálázás | 1 s intervallum, 10 s számítás, 10 párhuzamos kérés. HPA: 378%, 5 replika. |

#### Alacsony terhelés

Az alacsony terheléshez a ConfigMap értékeit ideiglenesen módosítom, az eredeti yaml manifest változatlanul hagyásával:

```bash
kubectl patch configmap load-generator-config -n saxhsh --type merge \
  -p '{"data":{"REQUEST_INTERVAL":"10","COMPUTE_DURATION":"0.1","CONCURRENT_REQUESTS":"1"}}'

kubectl rollout restart deployment/python-load-generator -n saxhsh

watch -n 5 'kubectl top pods -n saxhsh; echo; kubectl get hpa -n saxhsh'
```

Alacsony terhelés mellett a backend Podok CPU-használata 1m és 7m, memóriahasználatuk egyenként 27Mi. A HPA által mért átlagos CPU-kihasználtság 4%, ami jóval a beállított 50%-os célérték alatt van. A replikaszám a beállított minimumon, azaz kettőn stabilizálódott.

![Alacsony terhelés](screenshots/low-load.png)

#### Közepes terhelés

A ConfigMap eredeti értékeinek visszaállításával növelem a terhelést.

```bash
kubectl apply -f k8s/load-generator-configmap.yaml
kubectl rollout restart deployment/python-load-generator -n saxhsh

watch -n 5 'kubectl top pods -n saxhsh; echo; kubectl get hpa -n saxhsh'
```

A backend Podok CPU-használata 136–226m közé emelkedett, a HPA által mért átlagos CPU-kihasználtság 158%. A terhelés növekedésére reagálva a HPA a replikaszámot kettőről ötre növelte.

![Közepes terhelés](screenshots/f7.png)

#### Magas terhelés

```bash
kubectl patch configmap load-generator-config -n saxhsh --type merge \
  -p '{"data":{"REQUEST_INTERVAL":"1","COMPUTE_DURATION":"10","CONCURRENT_REQUESTS":"10"}}'

kubectl rollout restart deployment/python-load-generator -n saxhsh

watch -n 5 'kubectl top pods -n saxhsh; echo; kubectl get hpa -n saxhsh'
```

Magas terhelés mellett a backend Podok CPU-használata 136–476m között alakult. A HPA által mért átlagos CPU-kihasználtság 378%-ra emelkedett. Egyes Podok CPU-használata megközelítette az 500m CPU limitet.

Annak ellenére, hogy a CPU-kihasználtság jelentősen meghaladta az 50%-os célértéket, a replikaszám a beállított felső korlát miatt öt maradt.

![Magas terhelés](screenshots/f8.png)

## 6. Erőforrás-kezelés

A feladatban előírt CPU- és memóriabeállítások:

| Komponens | CPU request | CPU limit | Memória request | Memória limit |
| --- | ---: | ---: | ---: | ---: |
| Python backend | 100m | 500m | 128Mi | 256Mi |
| NGINX frontend | 50m | 250m | 64Mi | 128Mi |
| Terhelésgenerátor | 50m | 200m | 64Mi | 128Mi |

A CPU- és memóriahasználat méréséhez:

```bash
kubectl top pods -n "saxhsh"
kubectl top nodes
```

### Elméleti kérdések

**Mi a különbség a CPU request és a CPU limit között?**

A request a konténer ütemezésénél figyelembe vett CPU-igény, amely CPU-versenyhelyzetben az erőforrások elosztását is befolyásolja. A limit a felhasználható CPU-idő felső korlátja. A request nem azonos a tényleges CPU-fogyasztással. A 100m érték 0,1 logikai CPU-nak felel meg.

**Mi történik, ha a konténer a CPU limitnél több CPU-időt igényel?**

A kernel korlátozza a konténer CPU-időhöz jutását (CPU throttling). A számítás lassulhat, de a CPU-korlátozás önmagában nem eredményez konténerleállást.

**Mi történik a memórialimit túllépésekor?**

A memórialimit túllépése OOM-killhez vezethet. A Deployment által menedzselt Podban a konténer a restart policy alapján újraindulhat. A CPU-korlátozással ellentétben a memóriaigény nem kezelhető pusztán a végrehajtás lassításával.

**Miért fontos a CPU request a HPA számára?**

A CPU-kihasználtság százalékos értékéhez a HPA a CPU requesthez viszonyítja a tényleges használatot. Ha a szükséges request nincs megadva, az adott CPU-alapú kihasználtsági metrika nem számítható megfelelően.

**Melyik komponens fogyasztja várhatóan a legtöbb CPU-t magas terhelésnél?**

A Python backend, mert ott fut a CPU-intenzív számítás. A terhelésgenerátor elsősorban HTTP-kéréseket indít és válaszokra vár, az NGINX pedig a kéréseket továbbítja.

## 7. Horizontal Pod Autoscaling (HPA)

A `python-hpa` erőforrás az `autoscaling/v2` API-t használja, és a `python-backend` Deploymentet szabályozza.
A 100% feletti HPA-kihasználtság nem hibás mérés: a százalékos érték a CPU requesthez viszonyított. A mért 378%-os kihasználtság a 100m CPU request mellett átlagosan 378m CPU-használatnak felel meg.

- Minimális replica count: 2.
- Maximális replica count: 5.
- Célzott átlagos CPU-kihasználtság: 50%.

A HPA a CPU-használatot a CPU requesthez viszonyítja, nem a CPU limithez. A backend replikánkénti 100m CPU requestje mellett az 50%-os cél átlagosan 50m CPU-használatnak felel meg Podonként.

A kívánt replikaszám közelítő számítása:

```text
ceil(aktuális replikaszám × mért CPU-kihasználtság / célérték)
```

A tényleges skálázási döntést a minimum- és maximumértékek, a tolerancia, a metrikák elérhetősége, valamint a stabilizációs szabályok is befolyásolják. A terhelés csökkentése után a leskálázás ezért nem azonnali.

```bash
kubectl get hpa -n "saxhsh" -w
kubectl describe hpa python-hpa -n "saxhsh"
kubectl top pods -n "saxhsh"
```

### A. Minimum replikaszám

Terhelésgenerálás nélkül a backend Podok CPU-használata egyenként 1m, a HPA által mért átlagos kihasználtság 1%. A replikaszám a beállított minimumon, azaz kettőn marad.

![Minimum replikaszám](screenshots/f6.png)

### B. Felskálázás

A terhelés növelésével a HPA automatikusan növelte a backend replikaszámát kettőről ötre.

Közepes terhelés mellett az átlagos CPU-kihasználtság 158%, magas terhelés mellett pedig 378% volt. A replikaszám egyik esetben sem haladta meg a beállított ötös felső korlátot.

![HPA felskálázása](screenshots/f8.png)

### C. Leskálázás

A terhelésgenerátor leállításához annak replikaszámát nullára állítom:

```bash
kubectl scale deployment python-load-generator --replicas=0 -n saxhsh

watch -n 5 'kubectl top pods -n saxhsh; echo; kubectl get hpa -n saxhsh'
```

A terhelés megszüntetése után a backend CPU-kihasználtsága 1%-ra csökkent. A HPA a stabilizációs idő elteltével automatikusan visszaállította a replikaszámot ötről kettőre.

A két megmaradt backend Pod CPU-használata egyenként 1m, memóriahasználatuk 27Mi.

![HPA leskálázása](screenshots/f9.png)

## 8. Hibatűrés és alkalmazásfrissítés

### Podok helyreállítása

A Deployment meghatározza az alkalmazás kívánt állapotát és kezeli a frissítéseket. A hozzá tartozó ReplicaSet feladata a kívánt számú Pod fenntartása. Amennyiben egy Podot törlünk, a ReplicaSet új példányt hoz létre helyette.

A Service stabil hálózati végpontot biztosít a Podok előtt, így a klienseknek nem kell ismerniük az új példány IP-címét. A HPA a Deployment replikaszámát kezeli; egy Pod törlése önmagában nem változtatja meg ezt a kívánt replikaszámot. Több backendpéldány esetén a többi üzemkész Pod továbbra is képes kéréseket kiszolgálni. Az egyetlen NGINX Pod törlése esetén átmeneti kiesés lehetséges a pótpéldány elindulásáig.

#### Python backend Pod törlése

```bash
kubectl get pods -n saxhsh -l app=python-backend -w
```

Egy másik terminálban:

```bash
kubectl delete pod python-backend-747cc5dc66-q72cq -n saxhsh
curl http://10.254.2.85:32011/api/info
```

A Pod törlése után a ReplicaSet automatikusan létrehozott egy új, `rd8jc` végződésű Podot, amely körülbelül 4 másodperc alatt üzemkész állapotba került.

Az API-kérések sikeresek maradtak a helyreállítási kísérlet során. Az új Pod az üzemkész állapot elérése után szintén részt vett a kérések kiszolgálásában.

![Python backend helyreállítása](screenshots/f10.png)

#### NGINX frontend Pod törlése

```bash
kubectl get pods -n saxhsh -l app=nginx-frontend -w
```

Egy másik terminálban:

```bash
kubectl delete pod nginx-frontend-596c6bb4bb-rx7kf -n saxhsh

curl http://10.254.2.85:32011/
```

Az NGINX Pod törlése után a ReplicaSet automatikusan létrehozott egy új, `lbpjj` végződésű Podot, amely körülbelül 3 másodperc alatt üzemkész állapotba került.

A helyreállítást követően a frontend ismét elérhetővé vált a NodePorton keresztül, és sikeresen kiszolgálta a HTML-oldalt.

![NGINX frontend helyreállítása](screenshots/f11.png)

### NGINX-konfiguráció frissítése

A frontend HTML-oldala ConfigMap segítségével konfigurálható, így módosításához nem kell új NGINX konténer imaget építeni.

A kísérlet során módosítottam az `nginx/index.html` fájlban szereplő címsort, és egy új bekezdést helyeztem el az oldalon. Ezután újrageneráltam a ConfigMap yaml manifesztjét.

```bash
kubectl create configmap nginx-config \
  --from-file=index.html=nginx/index.html \
  --from-file=nginx.conf=nginx/nginx.conf \
  -n saxhsh \
  --dry-run=client -o yaml > k8s/nginx-configmap.yaml

kubectl apply -f k8s/nginx-configmap.yaml
kubectl rollout restart deployment/nginx-frontend -n saxhsh
kubectl rollout status deployment/nginx-frontend -n saxhsh
```

Mivel a ConfigMap fájljai `subPath` segítségével vannak mountolva a konténerbe, a módosított konfiguráció érvényesítéséhez szükséges a Deployment újraindítása.

Az új Pod létrejötte után a módosított HTML-oldal elérhetővé vált, miközben az NGINX image változatlan maradt.

![NGINX ConfigMap frissítése](screenshots/f12.png)

### Python alkalmazás frissítése

A Python alkalmazás `app.py` fájljában módosítottam a verziószámot és az üdvözlőüzenetet:

```python
VERSION = "2.0"
MESSAGE = "Hello from Python 2.0!"
```

Ezután elkészítettem és közzétettem az új konténer imaget:

```bash
docker build -t ghcr.io/tomin2003/python-homework:2.0 ./python-app
docker push ghcr.io/tomin2003/python-homework:2.0
```

A backend Deployment frissítése:

```bash
kubectl set image deployment/python-backend \
  python-backend=ghcr.io/tomin2003/python-homework:2.0 \
  -n saxhsh

kubectl rollout status deployment/python-backend -n saxhsh
```

A gördülő frissítés során a Deployment új ReplicaSetet hozott létre. Az új Podok fokozatosan vették át a régi példányok helyét.

Az API-végpontok ellenőrzése:

```bash
curl http://10.254.2.85:32011/api/message
curl http://10.254.2.85:32011/api/info
```

A frissítés sikeres volt: az API az új üdvözlőüzenetet és a 2.0 verziószámot adta vissza.

![Python alkalmazás gördülő frissítése](screenshots/f13.png)

### Terhelésgenerátor konfigurációjának frissítése

A terhelésgenerátor konfigurációjának módosítását az 5. fejezetben bemutatott terhelési kísérletek során végeztem el.

A `load-generator-config` ConfigMap paramétereit a `kubectl patch` paranccsal módosítottam, majd a Deploymentet újraindítottam, hogy az új környezeti változók érvényesüljenek.

A változtatás hatása a backend CPU-kihasználtságában is megfigyelhető volt: alacsony terhelés mellett 4%, közepes terhelés mellett 158%, magas terhelés mellett pedig 378% volt a HPA által mért kihasználtság.

A konfiguráció módosításához nem volt szükség új konténer image készítésére.

A részletes parancsok és mérési eredmények az 5. fejezetben, a HPA viselkedése pedig a 7. fejezetben található.

## 9. Helm

A teljes alkalmazás erőforrásait a `helm/webapp/` könyvtárban található Helm chart foglalja össze. A release neve `webapp`, a chart neve a saxhshHW. A Kubernetes-névtér saxhsh, nem külön `webapp` névtér.

A `values.yaml` segítségével módosíthatók a konténer imagek, a replikaszámok, a Service-portok, az erőforrásigények és -korlátok, a HPA paraméterei, valamint a generált terhelés jellemzői.

A `deploy.sh` szkript ellenőrzi a Helm rendelkezésre állását, a `helm upgrade --install` parancs segítségével telepíti vagy frissíti a release-t, végül megjeleníti annak állapotát. A telepítéshez a `--create-namespace` opció szolgál, ha a névtér még nem létezik és létrehozása engedélyezett.

A Helm telepítése előtt a kézzel telepített nyolc alkalmazáserőforrást el kell távolítani, hogy ne legyen név- és tulajdonosi ütközés. A névteret és az esetleges egyéb erőforrásokat nem kell törölni.

### A. A chart ellenőrzése

A Helm chart ellenőrzését a klaszteren rendelkezésre álló Helm v4.3.0 verzióval végeztem.

```bash
helm lint ./helm/webapp

helm template webapp ./helm/webapp -n saxhsh \
  | kubectl apply --dry-run=server -n saxhsh -f -
```

A lint ellenőrzés hibamentesen lefutott, a generált Kubernetes-manifeszteket pedig mind a nyolc erőforrás esetén sikeresen validálta a Kubernetes API-szerver.

### B. Telepítés

A korábban manuálisan telepített alkalmazáserőforrások eltávolítása után a Helm chartot a telepítőszkripttel telepítettem:

```bash
kubectl delete -f k8s/ -n saxhsh
./deploy.sh

helm list -n saxhsh
kubectl get pods,svc,hpa,configmap -n saxhsh
```

A `webapp` release sikeresen települt, és az alkalmazás működését a backend API elérésével is ellenőriztem:

```bash
curl http://10.254.2.85:32011/api/info
```

A válaszban a backend Pod neve és az alkalmazás `1.0` verziószáma jelent meg.

![Helm telepítés](screenshots/f14.png)

### C. Frissítés

A Helm release frissítése során a Python-alkalmazás konténerképének verzióját `2.0`-ra módosítom, valamint a terhelésgenerátor replikaszámát nullára állítom.

```bash
helm upgrade webapp ./helm/webapp \
  -n saxhsh \
  --set python.image.tag=2.0 \
  --set loadGenerator.replicas=0

kubectl rollout status deployment/python-backend -n saxhsh

helm history webapp -n saxhsh
helm get values webapp -n saxhsh

kubectl get pods -n saxhsh

curl http://10.254.2.85:32011/api/message
curl http://10.254.2.85:32011/api/info
```

Az első frissítési kísérlet során mezőtulajdonlási konfliktus alakult ki a Helm és a HPA között a backend Deployment `.spec.replicas` mezőjén.

A konfliktust a Deployment sablonjának módosításával oldottam fel:

```yaml
{{- if .Release.IsInstall }}
replicas: {{ .Values.python.replicas }}
{{- end }}
```

Ennek eredményeként a Helm csak a kezdeti telepítéskor határozza meg a replikaszámot, a későbbi skálázást pedig a HPA végzi.

A módosítást követően a Helm-frissítés sikeres volt. A release negyedik revíziója `deployed` állapotba került, a Python backend régi Podjait az új verziójú Podok váltották fel, a terhelésgenerátor pedig leállt.

Az `/api/message` és az `/api/info` végpontokon kapott válaszok igazolták, hogy az alkalmazás `2.0` verziója működik.

![Helm frissítés](screenshots/f15.png)

### D. Eltávolítás

```bash
helm uninstall webapp -n saxhsh

helm list -n saxhsh
kubectl get all,configmap -n saxhsh
```

Az eltávolítás során a Helm release által kezelt alkalmazáserőforrások törlődnek, a névtér azonban megmarad.

Az eltávolítás sikeresen megtörtént. A backend Podok szabályos leállítását követően a Helm release és az általa kezelt alkalmazáserőforrások eltűntek.

A `saxhsh` névtér aktív maradt, benne kizárólag a Kubernetes által automatikusan létrehozott `kube-root-ca.crt` ConfigMappel.

![Helm eltávolítása](screenshots/f16.png)

### E. Újratelepítés

Az alkalmazás a telepítőszkript ismételt futtatásával újratelepíthető az alapértelmezett konfigurációval:

```bash
./deploy.sh
kubectl rollout status deployment/python-backend -n saxhsh
kubectl get pods,svc,hpa -n saxhsh
curl http://10.254.2.85:32011/api/info
```

Az eltávolítást követően a `deploy.sh` szkript ismételt futtatásával sikeresen újratelepítettem az alkalmazást.

A Helm release újra létrejött az alapértelmezett konfigurációval. Az alkalmazás működését az `/api/info` végpont elérésével ellenőriztem, amely ismét az `1.0` verziószámot adta vissza.

A kísérlet igazolja, hogy az alkalmazás életciklusa teljes egészében kezelhető a Helm segítségével.

![Helm újratelepítése](screenshots/reinstall.png)

## 10. Teszteredmények

| # | Teszt | Elvárt eredmény | Bizonyíték |
| ---: | --- | --- | --- |
| 1 | Frontend elérése | Az NGINX kiszolgálja a HTML-oldalt | ![Frontend](screenshots/f1.png) |
| 2 | `/api/message` | JSON-válasz érkezik | ![JSON-válasz](screenshots/f2.png) |
| 3 | Ismételt `/api/info` | Legalább két eltérő backend hostname | ![Backend hostnevek](screenshots/f3.png) |
| 4 | `/api/compute` | Számítás eredménye érkezik | ![Prímszámítás](screenshots/f4.png) |
| 5 | Backend replikaszám | Legalább két backend Pod fut | ![Backend replikák](screenshots/f5.png) |
| 6 | Erőforrás-monitorozás | CPU- és memóriametrikák elérhetők | ![Erőforrás-használat](screenshots/f6.png) |
| 7 | Terhelés növelése | A backend CPU-használata emelkedik | ![Közepes terhelés](screenshots/f7.png) |
| 8 | HPA felskálázása | Replikaszám nő, legfeljebb ötig | ![Magas terhelés](screenshots/f8.png) |
| 9 | HPA leskálázása | A replikaszám visszaáll kettőre | ![HPA leskálázása](screenshots/f9.png) |
| 10 | Python Pod törlése | Új Pod jön létre | ![Python backend helyreállítása](screenshots/f10.png) |
| 11 | NGINX Pod törlése | Új Pod jön létre | ![NGINX frontend helyreállítása](screenshots/f11.png) |
| 12 | ConfigMap frissítése | Az új konfiguráció érvényesül | ![NGINX ConfigMap frissítése](screenshots/f12.png) |
| 13 | Python image frissítése | Sikeres rolling update | ![Python alkalmazás gördülő frissítése](screenshots/f13.png) |
| 14 | Helm install | Az alkalmazás erőforrásai létrejönnek | ![Helm telepítés](screenshots/f14.png) |
| 15 | Helm upgrade | A konfigurációváltozás érvényesül | ![Helm frissítés](screenshots/f15.png) |
| 16 | Helm uninstall | A release erőforrásai törlődnek | ![Helm eltávolítása](screenshots/f16.png) |

## Összegzés

A házi feladat során egy Python backendből, NGINX frontendből és konfigurálható terhelésgenerátorból álló alkalmazást valósítottam meg és telepítettem Kubernetes-környezetben.

A kísérletek során ellenőriztem az alkalmazás működését, a terheléselosztást, az erőforrás-kezelést, az automatikus skálázást, a Podok automatikus újralétrehozását és az alkalmazás gördülő frissítését.

Az alkalmazás teljes életciklusa Helm segítségével is kezelhető. A telepítést, frissítést, eltávolítást és újratelepítést a rendelkezésre álló Kubernetes-klaszteren teszteltem.

A mérési és tesztelési eredményeket a dokumentációban szereplő képernyőképek támasztják alá.

## 11. AI Disclaimer

A `README.md` keretszerkezetének kialakításához mesterséges intelligenciát vettem igénybe. Az elméleti kérdésekre adott válaszokat, a műszaki döntéseket és a `.yaml` leírófájlok tartalmát önállóan készítettem el.
