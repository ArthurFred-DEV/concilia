import argparse
from pathlib import Path

from .matching import reconcile
from .records import read_csv
from .report import save, summary


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="concilia", description="Compare o extrato bancário e o livro razão em CSV."
    )
    parser.add_argument("extrato", type=Path, help="extrato bancário em UTF-8")
    parser.add_argument("razao", type=Path, help="livro razão em UTF-8")
    parser.add_argument("-o", "--saida", type=Path, default=Path("relatorio"), help="nova pasta de saída")
    parser.add_argument("--dias", type=int, default=3, help="tolerância em dias corridos (padrão 3)")
    parser.add_argument("--centavos", type=int, default=0, help="diferença máxima em centavos (padrão 0)")
    args = parser.parse_args(argv)
    try:
        rows = reconcile(read_csv(args.extrato), read_csv(args.razao), args.dias, args.centavos)
        save(args.saida, rows, args.dias, args.centavos)
    except FileExistsError:
        parser.error(f"a pasta {args.saida} já existe. Escolha outra com -o.")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    counts = summary(rows)
    print(f"Sugeridos {counts['sugerido']} | Revisar {counts['revisar']} | Sem par {counts['sem_par']}")
    print((args.saida / "index.html").resolve())


if __name__ == "__main__":
    main()
