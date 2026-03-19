from dataclasses import dataclass
from enum import Enum
import json
from collections import defaultdict
from math import isclose
from datetime import time, datetime


class CategoriaLinha(Enum):
    ALIMENTADOR = "alimentador"
    CONVENCIONAL = "convencional"
    EXPRESSO = "expresso"
    INTERBAIRROS = "interbairros"
    JARDINEIRA = "jardineira"
    LIGEIRAO = "ligeirão"
    LINHA_DIRETA = "linha direta"
    MADRUGUEIRO = "madrugueiro"
    SERVICO_OPERADORES = "serviço aos operadores"
    TRONCAL = "troncal"


class TipoPonto(Enum):
    CHAPEU_CHINES = "chapéu chinês"
    CONCRETO = "concreto"
    DOMUS = "domus"
    ESPECIAL_MADRUGUEIRO = "especial madrugueiro"
    ESTACAO_TUBO = "estação tubo"
    FORA_PADRAO = "fora do padrão"
    LINHA_TURISTMO = "linha turismo"
    NOVO_MOBILIARIO = "novo mobiliário"
    OUTROS = "outros"
    PLACA_CANO = "placa em cano"
    PLACA_POSTE = "placa em poste"
    PLATAFORMA = "plataforma"
    SEM_DEMARCACO = "sem demarcação"
    DESCONHECIDO = ""


@dataclass
class Linha:
    cod: str
    nome: str
    categoria: CategoriaLinha


@dataclass
class Horarios:
    util: list[time]
    sabado: list[time]
    domingo_feriado: list[time]


@dataclass
class Ponto:
    endereco: str
    lat: float
    lon: float
    tipo: TipoPonto
    horarios: Horarios


@dataclass
class Trajeto:
    linha: Linha
    sentido: str
    shape: list[tuple[float]]
    pontos: list[Ponto]


def parse_coordinate(coord_str):
    if not coord_str:
        return 0.0
    return round(float(coord_str.replace(",", ".")), 6)


def parse_urbs_data():
    with open("linhas.json", "r", encoding="utf-8") as f:
        linhas_data = json.load(f)
    with open("trajetos.json", "r", encoding="utf-8") as f:
        trajetos_data = json.load(f)
    with open("pontos.json", "r", encoding="utf-8") as f:
        pontos_data = json.load(f)
    with open("cronograma.json", "r", encoding="utf-8") as f:
        cronograma_data = json.load(f)

    linhas_map = {
        item["COD"]: Linha(
            cod=item["COD"],
            nome=item["NOME"],
            categoria=CategoriaLinha(item["CATEGORIA_SERVICO"].lower()),
        )
        for item in linhas_data
    }

    horarions_map = defaultdict(lambda: {"1": [], "2": [], "3": []})
    for c in cronograma_data:
        cod = c.get("COD")
        num = c.get("NUM")
        dia = c.get("DIA")

        hora_obj = datetime.strptime(c.get("HORA"), "%H:%M").time()

        horarions_map[(cod, num)][dia].append(hora_obj)

    pontos_map = defaultdict(list)
    primeiros_pontos = defaultdict(list)
    for p in pontos_data:
        cod = p.get("COD")
        sentido = p.get("SENTIDO")
        num = p.get("NUM")

        lon = parse_coordinate(p.get("LON", "0"))
        lat = parse_coordinate(p.get("LAT", "0"))
        if int(p.get("SEQ", -1)) == 1:
            primeiros_pontos[cod].append((lon, lat, sentido))

        horarios = horarions_map[(cod, num)]

        horarios_obj = Horarios(
            util=horarios["1"], sabado=horarios["2"], domingo_feriado=horarios["3"]
        )

        pontos_map[(cod, sentido)].append(
            Ponto(
                endereco=p.get("NOME"),
                lon=lon,
                lat=lat,
                tipo=TipoPonto(p.get("TIPO", "").lower()),
                horarios=horarios_obj,
            )
        )

    shape_map = defaultdict(list)
    shps_to_sentido = dict()
    for t in trajetos_data:
        cod = t.get("COD")
        shp = t.get("SHP")
        trajeto_lat = parse_coordinate(t.get("LAT", "0"))
        trajeto_lon = parse_coordinate(t.get("LON", "0"))
        if shp not in shps_to_sentido:
            for lon, lat, sentido in primeiros_pontos[cod]:
                if isclose(trajeto_lon, lon, abs_tol=0.0001) and isclose(
                    trajeto_lat, lat, abs_tol=0.0001
                ):
                    shps_to_sentido[shp] = sentido
                    break
        sentido = shps_to_sentido.get(shp, "desconhecido")
        shape_map[(cod, sentido)].append((trajeto_lon, trajeto_lat))

    trajetos = []
    for (cod, sentido), coords in shape_map.items():
        if cod not in linhas_map:
            continue
        trajetos.append(
            Trajeto(
                linha=linhas_map[cod],
                sentido=sentido,
                shape=coords,
                pontos=pontos_map[(cod, sentido)],
            )
        )

    return trajetos


def export_to_geojson(lista_de_trajetos: list[Trajeto], filename="urbs_data.geojson"):
    features = []
    for trajeto in lista_de_trajetos:
        geometries = []
        pontos_data = []

        geometries.append({"type": "LineString", "coordinates": trajeto.shape})

        for ponto in trajeto.pontos:
            geometries.append({"type": "Point", "coordinates": (ponto.lon, ponto.lat)})
            horarios = {
                "dia_util": [h.isoformat() for h in ponto.horarios.util],
                "sabado": [h.isoformat() for h in ponto.horarios.sabado],
                "domingo_feriado": [
                    h.isoformat() for h in ponto.horarios.domingo_feriado
                ],
            }
            pontos_data.append(
                {
                    "endereco": ponto.endereco,
                    "horarios": horarios,
                    "tipo": ponto.tipo.value,
                }
            )

        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "GeometryCollection",
                    "geometries": geometries,
                },
                "properties": {
                    "nome_linha": trajeto.linha.nome,
                    "cod_linha": trajeto.linha.cod,
                    "categoria_linha": trajeto.linha.categoria.value,
                    "sentido": trajeto.sentido,
                    "pontos_data": pontos_data,
                },
            }
        )

    geojson_dict = {"type": "FeatureCollection", "features": features}

    with open(filename, "w", encoding="utf-8") as output:
        json.dump(geojson_dict, output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    trajetos = parse_urbs_data()
    export_to_geojson(trajetos)
