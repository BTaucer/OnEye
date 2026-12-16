import type { Metadata } from "next";
import { InfoPage } from "@/components/shared/InfoPage";
import { RulesViewTracker } from "@/components/shared/RulesContent";

export const metadata: Metadata = { title: "Pravila igre" };

export default function RulesPage() {
  return (
    <InfoPage title="Pravila igre">
      <RulesViewTracker />
      <h2>Što radiš</h2>
      <ul>
        <li>
          <strong>Ocjenjuješ:</strong> za svaku sliku odlučuješ hoće li je <em>propustiti u feed</em> ili{" "}
          <em>zaustaviti objavu</em>. Ne znaš koja je slika umjetna, a koja prava.
        </li>
        <li>
          <strong>Biraš:</strong> među umjetno generiranim slikama odabireš onu za koju misliš da će
          najuvjerljivije proći kao prava objava.
        </li>
      </ul>
      <h2>Tijek dnevnog izazova</h2>
      <ol>
        <li>Izazov je otvoren cijeli dan, do ponoći. Igraš sam/a, kad ti odgovara, u jednom hodu.</li>
        <li>Najprije ocijeniš sve slike. Glasovi nisu vidljivi drugima.</li>
        <li>Zatim među AI slikama odabereš jednu. Odabir je konačan i ne može se promijeniti.</li>
        <li>Odmah vidiš svoj rezultat: koje su slike bile AI, a koje prave i jesi li pogodio/la.</li>
        <li>
          Nakon ponoći se zbrajaju glasovi svih igrača. O svakoj slici odlučuje većina. Kod izjednačenja
          ili bez glasova nema većine i nitko ne dobiva bodove za tu sliku. Tada se objavljuju rezultati i bodovi.
        </li>
        <li>Slike se mogu ponoviti tek nakon što su sve slike iste vrste već bile na redu.</li>
      </ol>
      <h2>Bodovi</h2>
      <ul>
        <li>Dobivaš 1 bod ako je tvoju odabranu AI sliku većina propustila u feed.</li>
        <li>
          Dobivaš 1 bod za svaki točan glas: propustio/la si pravu sliku ili zaustavio/la umjetnu (na
          slikama s većinom).
        </li>
        <li>Slike koje većina propusti čine zajednički feed.</li>
      </ul>
      <h2>Fer igra</h2>
      <ul>
        <li>Nema dogovaranja s drugim igračima o odabirima ni glasovima.</li>
        <li>Dopušten je samo jedan račun po osobi.</li>
        <li>Administratori mogu isključiti račune koji krše pravila.</li>
      </ul>
    </InfoPage>
  );
}
