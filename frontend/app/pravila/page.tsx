import type { Metadata } from "next";
import { InfoPage } from "@/components/shared/InfoPage";
import { RulesViewTracker } from "@/components/shared/RulesContent";

export const metadata: Metadata = { title: "Pravila igre" };

export default function RulesPage() {
  return (
    <InfoPage title="Pravila igre">
      <RulesViewTracker />
      <h2>Dvije uloge</h2>
      <ul>
        <li>
          <strong>Igrač:</strong> među nekoliko umjetno generiranih slika odabireš onu za koju misliš da
          će najuvjerljivije proći kao prava objava na društvenoj mreži.
        </li>
        <li>
          <strong>Porotnik:</strong> ako te sustav izabere u žiri, za svaku sliku odlučuješ hoće li je{" "}
          <em>propustiti u feed</em> ili <em>zaustaviti objavu</em>.
        </li>
      </ul>
      <h2>Tijek dnevnog kruga</h2>
      <ol>
        <li>Svaki dan imaš jedan odabir slike. Odabir je konačan i ne može se promijeniti.</li>
        <li>
          Poroti se prikazuju odabrane slike pomiješane s pravim fotografijama. Ne znaš koja je slika
          umjetna, a koja prava.
        </li>
        <li>
          Glasovi porotnika nisu vidljivi drugima. Svoje vlastite odabrane slike ne glasaš.
        </li>
        <li>
          O svakoj slici odlučuje većina glasova. Kod izjednačenja ili bez glasova nema većine i nitko
          ne dobiva bodove za tu sliku.
        </li>
        <li>Na kraju dana otkriva se podrijetlo svake slike, odluke porote, broj glasova i bodovi.</li>
      </ol>
      <h2>Bodovi</h2>
      <ul>
        <li>Igrač dobiva 1 bod za svaku svoju odabranu sliku koju je porota propustila u feed.</li>
        <li>
          Porotnik dobiva 1 bod za svaki točan glas: propustio je pravu sliku ili zaustavio umjetnu (na
          slikama s većinom).
        </li>
        <li>Slike koje porota propusti čine zajednički feed.</li>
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
