# Предиктивное управление совместной транспортировкой подвешенного груза группой БПЛА с учётом ограничений тяги

[![Build](https://github.com/ropraname/misis-uav-payload-article/actions/workflows/build.yml/badge.svg)](https://github.com/ropraname/misis-uav-payload-article/actions/workflows/build.yml)

Саргин Ярослав Сергеевич, БПМ-23-РК-1, НИТУ «МИСИС».

Предварительная статья для ПЗ-3 по дисциплине «Научное письмо».

## Задача

Несколько БПЛА переносят общий груз на тросах по заданной траектории.
Исследуется модификация совместного предиктивного управления, учитывающая
доступную тягу аппаратов и запас для компенсации возмущений. Качество управления
будет оцениваться по точности переноса и соблюдению ограничений.

Пока подготовлены постановка задачи и описание метода. Эксперименты запланированы.

## Статья

- Исходник: [article.tex](article.tex).
- PDF: `article.pdf` в разделе `Artifacts` последнего успешного запуска [Actions](https://github.com/ropraname/misis-uav-payload-article/actions/workflows/build.yml).

Локальная сборка через Tectonic:

```sh
make article
# Результат: build/article.pdf
```

