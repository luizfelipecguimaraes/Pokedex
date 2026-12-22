import httpx
from pathlib import Path
from datetime import date
from typing import Annotated, Literal
from urllib.parse import quote
from pydantic import BaseModel, Field, StringConstraints, model_validator

TextoIdentificador = Annotated[str, StringConstraints(strict=True, pattern=r"\S")]

class NumeroCardCorpus(BaseModel):
    short: TextoIdentificador
    printed: TextoIdentificador

AcabamentoCardCorpus = Literal["non_holo", "holo", "reverse_holo"]


ACABAMENTOS = {
    "non_holo": "NORMAL",
    "holo": "FOIL",
    "reverse_holo": "REVERSE_FOIL",
}


class FrenteCardCorpus(BaseModel):
    image: TextoIdentificador | None = None


class PictureCardCorpus(BaseModel):
    front: FrenteCardCorpus | None = None


class RegistroComImagemCardCorpus(BaseModel):
    picture: PictureCardCorpus | None = None

    @property
    def imagem_url(self) -> str | None:
        if self.picture is None or self.picture.front is None:
            return None

        imagem_id = self.picture.front.image
        if imagem_id is None:
            return None

        return f"https://img.cardcorpus.com/s1/480/{quote(imagem_id, safe='')}.avif"

    
class VarianteCardCorpus(RegistroComImagemCardCorpus):
    id: TextoIdentificador
    finish: AcabamentoCardCorpus
    role: TextoIdentificador | None = None

    @property
    def acabamento(self) -> str:
        return ACABAMENTOS[self.finish]


class ArtistaCardCorpus(BaseModel):
    name: TextoIdentificador


class LancamentoCardCorpus(BaseModel):
    data: date | None = Field(default=None, alias="date")


CATEGORIAS = {
    "pokemon": "POKEMON",
    "trainer": "TREINADOR",
    "energy": "ENERGIA",
}

RARIDADES = {
    "Common": "COMMON",
    "Uncommon": "UNCOMMON",
    "Rare": "RARE",
    "Illustration Rare": "ILLUSTRATION_RARE",
    "Ultra Rare": "ULTRA_RARE",
    "Double Rare": "DOUBLE_RARE",
    "Special Illustration Rare": "SPECIAL_ILLUSTRATION_RARE",
    "Hyper Rare": "HYPER_RARE",
}


class CartaCardCorpus(RegistroComImagemCardCorpus):
    id: TextoIdentificador
    expansao_externa: TextoIdentificador = Field(alias="set")
    name: TextoIdentificador
    language: Literal["pt"]
    number: NumeroCardCorpus
    variants: list[VarianteCardCorpus]
    artists: list[ArtistaCardCorpus] | None = None
    nome_en: TextoIdentificador | None = Field(default=None, alias="englishName")
    marca_regulacao: TextoIdentificador | None = Field(
        default=None, alias="regulationMark"
    )
    lancamento: LancamentoCardCorpus | None = Field(default=None, alias="released")
    categoria_origem: TextoIdentificador | None = Field(default=None, alias="cardType")
    raridade_origem: TextoIdentificador | None = Field(default=None, alias="rarity")

    @property
    def nomes_artistas(self) -> list[str] | None:
        if self.artists is None:
            return None
        return [artista.name for artista in self.artists]

    @property
    def categoria(self) -> str | None:
        return CATEGORIAS.get(self.categoria_origem)

    @property
    def raridade(self) -> str | None:
        return RARIDADES.get(self.raridade_origem)

    @model_validator(mode="after")
    def conferir_ids_de_variante(self):
        ids_vistos: set[str] = set()

        for variante in self.variants:
            if variante.id in ids_vistos:
                raise ValueError(
                    f"ID de variante repetido {variante.id!r} na carta {self.id!r}."
                )
            ids_vistos.add(variante.id)

        return self


class SerieCardCorpus(BaseModel):
    id: TextoIdentificador
    name: TextoIdentificador
    nome_en: TextoIdentificador | None = Field(default=None, alias="englishName")


class ExpansaoCardCorpus(BaseModel):
    id: Literal["portuguese/scarlet-violet-151"]
    catalog: Literal["portuguese"]
    language: Literal["pt"]
    card_count: int = Field(alias="cardCount", strict=True, ge=0)
    cards: list[CartaCardCorpus]
    era: SerieCardCorpus
    name: TextoIdentificador
    nome_en: TextoIdentificador | None = Field(default=None, alias="englishName")
    codigo: TextoIdentificador | None = Field(default=None, alias="code")
    lancamento: LancamentoCardCorpus | None = Field(default=None, alias="released")
    total_regular_declarado: int | None = Field(
        default=None, alias="printedTotal", strict=True, ge=0
    )
    total_declarado: int | None = Field(
        default=None, alias="actualTotal", strict=True, ge=0
    )
    logo_id: TextoIdentificador | None = Field(default=None, alias="logo")
    simbolo_id: TextoIdentificador | None = Field(default=None, alias="symbol")

    @model_validator(mode="after")
    def conferir_cartas(self):
        ids_vistos: set[str] = set()
        numeros_vistos: dict[str, str] = {}

        for carta in self.cards:
            if carta.expansao_externa != self.id:
                raise ValueError(
                    f"Carta {carta.id!r} aponta para {carta.expansao_externa!r}; "
                    f"a expansão esperada é {self.id!r}."
                )

            if carta.id in ids_vistos:
                raise ValueError(
                    f"ID de carta repetido na expansão {self.id!r}: {carta.id!r}."
                )
            ids_vistos.add(carta.id)
            numero = carta.number.short
            if numero in numeros_vistos:
                raise ValueError(
                    f"Número de carta repetido {numero!r} na expansão {self.id!r}: "
                    f"IDs externos {numeros_vistos[numero]!r} e {carta.id!r}."
                )
            numeros_vistos[numero] = carta.id

        if self.card_count != len(self.cards):
            raise ValueError(
                f"cardCount informa {self.card_count}, "
                f"mas a lista contém {len(self.cards)} cartas."
            )

        return self


URL_EXPANSAO_151 = (
    "https://pokemon.cardcorpus.com/v1/sets/portuguese/scarlet-violet-151.json"
)


def validar_expansao(conteudo: bytes) -> ExpansaoCardCorpus:
    return ExpansaoCardCorpus.model_validate_json(conteudo)


def ler_expansao_local(caminho: Path) -> ExpansaoCardCorpus:
    return validar_expansao(caminho.read_bytes())


def consultar_expansao_151(cliente: httpx.Client) -> ExpansaoCardCorpus:
    resposta = cliente.get(URL_EXPANSAO_151, timeout=15.0)
    resposta.raise_for_status()
    return validar_expansao(resposta.content)