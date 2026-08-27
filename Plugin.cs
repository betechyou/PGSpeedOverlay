using System;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using Il2CppInterop.Runtime.Injection;
using UnityEngine;

namespace PGSpeedOverlay;

[BepInPlugin(PluginGuid, PluginName, PluginVersion)]
public sealed class Plugin : BasePlugin
{
    public const string PluginGuid = "com.pgmods.speedoverlay";
    public const string PluginName = "PG Speed Overlay";
    public const string PluginVersion = "0.3.0";

    internal static ManualLogSource Logger;
    internal static ConfigFile PluginConfig;

    internal static ConfigEntry<float> ConfigDisplayHz;
    internal static ConfigEntry<float> ConfigSmoothing;

    internal static ConfigEntry<float> ConfigStopConfirmTime;
    internal static ConfigEntry<float> ConfigStopThreshold;

    internal static ConfigEntry<float> ConfigOverlayWidth;
    internal static ConfigEntry<float> ConfigOverlayHeight;
    internal static ConfigEntry<int> ConfigSmallFontSize;
    internal static ConfigEntry<float> ConfigBackgroundOpacity;
    internal static ConfigEntry<float> ConfigOverlayX;
    internal static ConfigEntry<float> ConfigOverlayY;

    public override void Load()
    {
        Logger = Log;
        PluginConfig = Config;

        BindConfiguration();

        ClassInjector.RegisterTypeInIl2Cpp<SpeedOverlayBehaviour>();

        var host = new GameObject("PGSpeedOverlay.Host");
        host.hideFlags = HideFlags.HideAndDontSave;
        UnityEngine.Object.DontDestroyOnLoad(host);
        host.AddComponent<SpeedOverlayBehaviour>();

        Log.LogInfo($"{PluginName} {PluginVersion} loaded.");
        Log.LogInfo("HOME = show/hide | ALT+M = reload config");
    }

    private void BindConfiguration()
    {
        ConfigDisplayHz = Config.Bind(
            "Speed",
            "DisplayHz",
            3.0f,
            "Quantidade de atualizacoes do valor SPEED por segundo."
        );

        ConfigSmoothing = Config.Bind(
            "Speed",
            "Smoothing",
            0.75f,
            "Suavizacao do SPEED. 1.0 = resposta imediata; valores menores = mais suave."
        );

        ConfigStopConfirmTime = Config.Bind(
            "Trip",
            "StopConfirmTime",
            0.40f,
            "Tempo em segundos parado antes do TRIP atual ser salvo como LAST."
        );

        ConfigStopThreshold = Config.Bind(
            "Trip",
            "StopThreshold",
            0.03f,
            "Velocidade minima em m/s considerada movimento."
        );

        ConfigOverlayWidth = Config.Bind(
            "Overlay",
            "Width",
            235.0f,
            "Largura total do overlay em pixels."
        );

        ConfigOverlayHeight = Config.Bind(
            "Overlay",
            "Height",
            96.0f,
            "Altura total do overlay em pixels."
        );

        ConfigSmallFontSize = Config.Bind(
            "Overlay",
            "SmallFontSize",
            11,
            "Tamanho da fonte de PEAK, LAST e TRIP. O texto SPEED permanece fixo em 18."
        );

        ConfigBackgroundOpacity = Config.Bind(
            "Overlay",
            "BackgroundOpacity",
            0.90f,
            "Opacidade do fundo entre 0.0 e 1.0. Ex.: 0.90 = 90%."
        );

        ConfigOverlayX = Config.Bind(
            "Overlay",
            "X",
            18.0f,
            "Posicao horizontal do overlay em pixels a partir da esquerda."
        );

        ConfigOverlayY = Config.Bind(
            "Overlay",
            "Y",
            70.0f,
            "Posicao vertical do overlay em pixels a partir do topo."
        );
    }
}

public sealed class SpeedOverlayBehaviour : MonoBehaviour
{
    private const float SearchInterval = 2.0f;

    // Mantidos fixos por seguranca: sao filtros contra teleportes/trocas de area.
    private const float TeleportDistanceThreshold = 12.0f;
    private const float TeleportSpeedThreshold = 60.0f;

    private Transform _playerTransform;
    private Vector3 _lastPosition;
    private bool _haveLastPosition;
    private float _nextSearchTime;

    private float _accumulatedDistance;
    private float _accumulatedTime;
    private float _displaySpeed;
    private float _peakSpeed;

    private bool _tripActive;
    private float _currentTripDistance;
    private float _lastTripDistance;
    private float _stoppedTime;

    private bool _visible = true;

    private float _overlayX = 18f;
    private float _overlayY = 70f;

    private bool _dragging;
    private Vector2 _dragOffset;

    private GUIStyle _boxStyle;
    private GUIStyle _smallStyle;

    public SpeedOverlayBehaviour(IntPtr ptr) : base(ptr)
    {
    }

    private void Start()
    {
        ApplyConfigPosition();
    }

    private void Update()
    {
        if (Input.GetKeyDown(KeyCode.Home))
            _visible = !_visible;

        bool altDown =
            Input.GetKey(KeyCode.LeftAlt) ||
            Input.GetKey(KeyCode.RightAlt);

        if (altDown && Input.GetKeyDown(KeyCode.M))
            ReloadConfiguration();

        if (_playerTransform == null)
        {
            if (Time.unscaledTime >= _nextSearchTime)
            {
                _nextSearchTime = Time.unscaledTime + SearchInterval;
                FindLocalPlayer();
            }

            return;
        }

        Vector3 currentPosition = _playerTransform.position;

        if (!_haveLastPosition)
        {
            _lastPosition = currentPosition;
            _haveLastPosition = true;
            return;
        }

        float dt = Time.unscaledDeltaTime;
        if (dt <= 0.00001f)
            return;

        // Velocidade e distancia horizontal real (X/Z).
        // O eixo Y e ignorado, portanto saltos/quedas nao inflam a leitura.
        float dx = currentPosition.x - _lastPosition.x;
        float dz = currentPosition.z - _lastPosition.z;
        float frameDistance = Mathf.Sqrt(dx * dx + dz * dz);

        _lastPosition = currentPosition;

        float frameSpeed = frameDistance / dt;

        if (frameDistance > TeleportDistanceThreshold &&
            frameSpeed > TeleportSpeedThreshold)
        {
            ResetSpeedMeasurement();
            CancelCurrentTrip();

            _lastPosition = currentPosition;
            _haveLastPosition = true;
            return;
        }

        float stopThreshold = Mathf.Max(0f, Plugin.ConfigStopThreshold.Value);
        bool moving = frameSpeed >= stopThreshold;

        // ========================================================
        // TRIP / LAST
        // Distancia calculada a cada frame, independentemente do DisplayHz.
        // ========================================================

        if (moving)
        {
            if (!_tripActive)
            {
                _tripActive = true;
                _currentTripDistance = 0f;
            }

            _currentTripDistance += frameDistance;
            _stoppedTime = 0f;
        }
        else if (_tripActive)
        {
            _stoppedTime += dt;

            float stopConfirmTime =
                Mathf.Max(0f, Plugin.ConfigStopConfirmTime.Value);

            if (_stoppedTime >= stopConfirmTime)
            {
                _lastTripDistance = _currentTripDistance;
                _currentTripDistance = 0f;
                _tripActive = false;
                _stoppedTime = 0f;
            }
        }

        // ========================================================
        // SPEED
        // ========================================================

        _accumulatedDistance += frameDistance;
        _accumulatedTime += dt;

        float displayHz = Mathf.Max(0.1f, Plugin.ConfigDisplayHz.Value);
        float displayInterval = 1f / displayHz;

        if (_accumulatedTime >= displayInterval)
        {
            float measuredSpeed =
                _accumulatedDistance / _accumulatedTime;

            if (measuredSpeed < stopThreshold)
                measuredSpeed = 0f;

            float smoothing =
                Mathf.Clamp01(Plugin.ConfigSmoothing.Value);

            _displaySpeed = Mathf.Lerp(
                _displaySpeed,
                measuredSpeed,
                smoothing
            );

            if (_displaySpeed < stopThreshold)
                _displaySpeed = 0f;

            if (_displaySpeed > _peakSpeed)
                _peakSpeed = _displaySpeed;

            _accumulatedDistance = 0f;
            _accumulatedTime = 0f;
        }
    }

    private void FindLocalPlayer()
    {
        try
        {
            GameObject player =
                GameObject.FindGameObjectWithTag("Player");

            if (player == null)
                return;

            _playerTransform = player.transform;
            if (_playerTransform == null)
                return;

            _lastPosition = _playerTransform.position;
            _haveLastPosition = true;

            _accumulatedDistance = 0f;
            _accumulatedTime = 0f;

            Plugin.Logger.LogInfo(
                $"Player found: {_playerTransform.gameObject.name}"
            );
        }
        catch
        {
            // Falha silenciosa durante loading/troca de area.
        }
    }

    private void ReloadConfiguration()
    {
        try
        {
            Plugin.PluginConfig.Reload();

            ApplyConfigPosition();

            // Recria apenas estilos/visual.
            // SPEED, PEAK, TRIP e LAST nao sao zerados.
            _boxStyle = null;
            _smallStyle = null;

            if (_playerTransform == null)
            {
                _nextSearchTime = 0f;
                FindLocalPlayer();
            }

            Plugin.Logger.LogInfo(
                "Configuration reloaded from disk via Alt+M."
            );
        }
        catch (Exception ex)
        {
            Plugin.Logger.LogWarning(
                $"Config reload failed: {ex.Message}"
            );
        }
    }

    private void ApplyConfigPosition()
    {
        _overlayX = Plugin.ConfigOverlayX.Value;
        _overlayY = Plugin.ConfigOverlayY.Value;
    }

    private void SaveOverlayPosition()
    {
        try
        {
            Plugin.ConfigOverlayX.Value = _overlayX;
            Plugin.ConfigOverlayY.Value = _overlayY;
            Plugin.PluginConfig.Save();
        }
        catch (Exception ex)
        {
            Plugin.Logger.LogDebug(
                $"Could not save overlay position: {ex.Message}"
            );
        }
    }

    private void ResetSpeedMeasurement()
    {
        _displaySpeed = 0f;
        _accumulatedDistance = 0f;
        _accumulatedTime = 0f;
        _haveLastPosition = false;
    }

    private void CancelCurrentTrip()
    {
        _tripActive = false;
        _currentTripDistance = 0f;
        _stoppedTime = 0f;
    }

    private void OnGUI()
    {
        if (!_visible)
            return;

        EnsureStyles();

        float width = Mathf.Max(120f, Plugin.ConfigOverlayWidth.Value);
        float height = Mathf.Max(70f, Plugin.ConfigOverlayHeight.Value);

        _overlayX = Mathf.Clamp(
            _overlayX,
            0f,
            Mathf.Max(0f, Screen.width - width)
        );

        _overlayY = Mathf.Clamp(
            _overlayY,
            0f,
            Mathf.Max(0f, Screen.height - height)
        );

        Rect overlayRect =
            new Rect(_overlayX, _overlayY, width, height);

        string mainText = _playerTransform == null
            ? "SPEED  --.-- m/s"
            : $"SPEED  {_displaySpeed:0.00} m/s";

        // Background configuravel. O informativo SPEED permanece com
        // fontSize 18 e cor quase branca, como na versao anterior.
        Color oldBackgroundColor = GUI.backgroundColor;

        float opacity =
            Mathf.Clamp01(Plugin.ConfigBackgroundOpacity.Value);

        GUI.backgroundColor = new Color(
            oldBackgroundColor.r,
            oldBackgroundColor.g,
            oldBackgroundColor.b,
            oldBackgroundColor.a * opacity
        );

        GUI.Box(
            overlayRect,
            mainText,
            _boxStyle
        );

        GUI.backgroundColor = oldBackgroundColor;

        string peakLine = _playerTransform == null
            ? "procurando jogador..."
            : $"PEAK  {_peakSpeed:0.00} m/s";

        GUI.Label(
            new Rect(
                _overlayX + 8f,
                _overlayY + 38f,
                width - 16f,
                20f
            ),
            peakLine,
            _smallStyle
        );

        float shownTrip =
            _tripActive ? _currentTripDistance : 0f;

        string tripLine;

        if (_playerTransform == null)
        {
            tripLine = "LAST --.-- m   |   TRIP --.-- m";
        }
        else
        {
            tripLine =
                $"LAST {_lastTripDistance:0.00} m   |   TRIP {shownTrip:0.00} m";
        }

        GUI.Label(
            new Rect(
                _overlayX + 8f,
                _overlayY + 62f,
                width - 16f,
                22f
            ),
            tripLine,
            _smallStyle
        );

        HandleDragging(overlayRect);
    }

    private void HandleDragging(Rect overlayRect)
    {
        Event e = Event.current;
        if (e == null)
            return;

        Vector2 mouse = e.mousePosition;

        if (e.type == EventType.MouseDown &&
            e.button == 0 &&
            overlayRect.Contains(mouse))
        {
            _dragging = true;

            _dragOffset = new Vector2(
                mouse.x - _overlayX,
                mouse.y - _overlayY
            );

            e.Use();
        }
        else if (e.type == EventType.MouseDrag &&
                 e.button == 0 &&
                 _dragging)
        {
            _overlayX = mouse.x - _dragOffset.x;
            _overlayY = mouse.y - _dragOffset.y;

            _overlayX = Mathf.Clamp(
                _overlayX,
                0f,
                Mathf.Max(0f, Screen.width - overlayRect.width)
            );

            _overlayY = Mathf.Clamp(
                _overlayY,
                0f,
                Mathf.Max(0f, Screen.height - overlayRect.height)
            );

            e.Use();
        }
        else if (e.type == EventType.MouseUp &&
                 e.button == 0 &&
                 _dragging)
        {
            _dragging = false;
            SaveOverlayPosition();
            e.Use();
        }
    }

    private void EnsureStyles()
    {
        if (_boxStyle != null && _smallStyle != null)
            return;

        // SPEED: mantido exatamente em 18 e quase branco.
        _boxStyle = new GUIStyle(GUI.skin.box)
        {
            fontSize = 18,
            fontStyle = FontStyle.Bold,
            alignment = TextAnchor.UpperCenter,
            padding = new RectOffset(8, 8, 8, 8)
        };

        Color speedColor =
            new Color(0.95f, 0.95f, 0.95f, 1f);

        _boxStyle.normal.textColor = speedColor;
        _boxStyle.hover.textColor = speedColor;
        _boxStyle.active.textColor = speedColor;
        _boxStyle.focused.textColor = speedColor;

        int smallFontSize =
            Mathf.Clamp(Plugin.ConfigSmallFontSize.Value, 6, 40);

        _smallStyle = new GUIStyle(GUI.skin.label)
        {
            fontSize = smallFontSize,
            alignment = TextAnchor.MiddleCenter
        };
    }
}
