# Alternativa NGSO: mapa geografico do PBO

Arquivo final: `../fig_mapa_pbo_geografico_ngso.png`.
Esta alternativa nao substitui `../fig_mapa_pbo_geografico.png`.

## Reproducao

Na raiz do repositorio, em um ambiente com as dependencias do SHARC:

```powershell
python tools/prepare_tcc_pbo_ngso.py
node tools/capture_tcc_pbo_ngso.cjs
```

O capturador usa Playwright/Chrome e requer acesso aos recursos Cesium e ao
provedor de imagens configurado no visualizador NGSO. Reutiliza o frame
arquivado em `../tcc_geographic_capture/original_backend_frame.json` apenas
para inicializar o frontend existente; nao executa uma campanha.

## Significado da figura

- Configuracao ilustrativa de 340 km; raio da celula de 25,803 km.
- Faixa externa ao Paraguai de 50 km; reducao de potencia de 10 dB.
- As funcoes geometricas e a precedencia das zonas sao as do SHARC.
- Malha ilustrativa com semente 838. Nao representa os feixes ativos de um snapshot.
- Todas as celulas elegiveis na regiao capturada sao mostradas, independentemente de LF.
- O centro decide a classe. Poligonos de celulas sao recortados na area de
  servico somente para apresentacao; nao representam contornos fisicos de irradiacao.
- O contorno nacional e o mesmo Natural Earth 1:110m usado pela campanha;
  pode divergir do detalhe visual da imagem de satelite em grande ampliacao.
- Satelites, cones, UEs e marcador FS ficam ocultos apenas nesta captura.
- A camada do PBO e independente da heuristica de borda usada pela interface
  demonstrativa antiga. Nenhum arquivo do frontend foi modificado.

`selection.geojson` permite inspecionar as celulas e suas classes;
`metadata.json` registra a verificacao geometrica;
`validation.json` registra a captura, contagem das entidades e creditos.
