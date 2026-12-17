1. What is the role of a Deployment? - Mi a Deployment szerepe?

A Deployment deklaratív módon határozza meg az alkalmazás
kívánt állapotát: a futtatandó konténer image-et, a
replikaszámot és a Podok konfigurációját. A Deployment kezeli
az alkalmazás gördülő frissítését is.


2. What is the role of a ReplicaSet? - Mi a ReplicaSet szerepe?

A ReplicaSet gondoskodik arról, hogy a kívánt számú Pod
folyamatosan rendelkezésre álljon. Egy Pod törlése esetén
új példányt hoz létre. A ReplicaSetet általában a Deployment
hozza létre és kezeli.


3. What is the role of a Service? - Mi a Service szerepe?

A Service stabil hálózati végpontot (IP-címet és DNS-nevet)
biztosít a Podok számára, és elosztja közöttük a beérkező
forgalmat. Erre azért van szükség, mert a Podok IP-címe
az újralétrehozás során megváltozhat.


4. Why does deleting a Pod not permanently break the application? - Miért nem okozza egy Pod törlése az alkalmazás végleges
   leállását?

A ReplicaSet észleli, hogy a Podok száma a kívánt replikaszám
alá csökkent, ezért új Podot hoz létre. Eközben a többi
üzemképes replika továbbra is képes kiszolgálni a kéréseket.
Egyetlen replika esetén átmeneti kiesés előfordulhat.


5. What happens to the HPA replica count when a Python Pod is deleted? - Mi történik a HPA által meghatározott replikaszámmal,
   ha egy Python Podot törlünk?

Egy Pod törlése önmagában nem módosítja a HPA által
meghatározott kívánt replikaszámot. A ReplicaSet pótolja
a hiányzó Podot, miközben a HPA továbbra is a CPU-metrikák
alapján szabályozza a Deployment replikaszámát.
