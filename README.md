PG SPEED OVERLAY 0.3.0
======================

FUNCIONALIDADES
---------------
- SPEED: velocidade horizontal fisica real do personagem em m/s.
- PEAK: maior SPEED registrada na sessao.
- TRIP: metros percorridos no trajeto atual.
- LAST: metros percorridos no ultimo trajeto concluido.
- Saltos e quedas nao aumentam a leitura: o eixo Y e ignorado.
- SPEED atualiza 3 vezes por segundo por padrao.
- TRIP e calculado a cada frame, portanto nao perde precisao por causa dos 3 Hz.
- Overlay arrastavel com o botao esquerdo do mouse.
- A posicao arrastada e salva automaticamente no arquivo .cfg.
- HOME mostra/oculta o overlay.
- ALT+M rele o arquivo .cfg sem reiniciar o Project Gorgon.

REQUISITOS
----------
- Project Gorgon
- BepInEx 6 IL2CPP ja instalado e funcionando
- Interop files ja gerados
- .NET SDK capaz de compilar net6.0

PASSO A PASSO - INSTALACAO / COMPILACAO
---------------------------------------
1. Extraia esta pasta, por exemplo em:

   C:\PGMods\PGSpeedOverlay_0.3.0

2. Abra o CMD.

3. Entre na pasta:

   cd C:\PGMods\PGSpeedOverlay_0.3.0

4. Execute:

   build.bat

   O caminho padrao do jogo usado pelo script e:

   C:\Program Files (x86)\Steam\steamapps\common\Project Gorgon

5. Se o seu Project Gorgon estiver em outro local, use:

   build.bat "D:\SteamLibrary\steamapps\common\Project Gorgon"

6. Se aparecer "Build succeeded", a DLL sera copiada automaticamente para:

   Project Gorgon\BepInEx\plugins\PGSpeedOverlay\PGSpeedOverlay.dll

7. O arquivo de configuracao padrao sera copiado para:

   Project Gorgon\BepInEx\config\com.pgmods.speedoverlay.cfg

   IMPORTANTE:
   Se esse .cfg ja existir, o build.bat NAO o sobrescreve.

8. Inicie o Project Gorgon.

9. No log do BepInEx, procure:

   Loading [PG Speed Overlay 0.3.0]
   PG Speed Overlay 0.3.0 loaded.
   Player found: localPlayer - entity_XXXXXX

HOTKEYS
-------
HOME
  Mostra/oculta o overlay.

ALT+M
  Rele o arquivo:

  BepInEx\config\com.pgmods.speedoverlay.cfg

  Nao reinicia o jogo e nao zera SPEED/PEAK/TRIP/LAST.

COMO ALTERAR O PLUGIN SEM RECOMPILAR
------------------------------------
1. Mantenha o Project Gorgon aberto.

2. Abra:

   Project Gorgon\BepInEx\config\com.pgmods.speedoverlay.cfg

3. Altere o valor desejado.

4. Salve o arquivo.

5. Volte ao jogo.

6. Pressione ALT+M.

7. A nova configuracao sera aplicada imediatamente.

EXEMPLOS
--------
Alterar SPEED de 3 para 5 atualizacoes por segundo:

   [Speed]
   DisplayHz = 5

Alterar fonte de PEAK/LAST/TRIP de 11 para 13:

   [Overlay]
   SmallFontSize = 13

Alterar opacidade para 75%:

   [Overlay]
   BackgroundOpacity = 0.75

Alterar tamanho da caixa:

   [Overlay]
   Width = 250
   Height = 100

Alterar tempo necessario parado para encerrar um TRIP:

   [Trip]
   StopConfirmTime = 0.60

Depois de qualquer uma dessas mudancas:

   Salvar .cfg -> ALT+M

ARRASTAR O OVERLAY
------------------
Clique e segure o botao esquerdo do mouse sobre a caixa.
Arraste para a posicao desejada e solte.

Ao soltar, X e Y sao gravados automaticamente em:

   com.pgmods.speedoverlay.cfg

Portanto, a posicao permanece nas proximas sessoes.

O QUE AINDA EXIGE RECOMPILAR
----------------------------
ALT+M recarrega CONFIGURACOES, nao codigo C#.

Mudancas estruturais ainda exigem:

   editar Plugin.cs
   -> build.bat
   -> reiniciar o Project Gorgon para carregar a nova DLL

Exemplos de mudancas estruturais:
- adicionar um novo indicador;
- mudar a formula de TRIP;
- adicionar uma nova hotkey;
- mudar a logica de deteccao do jogador.
