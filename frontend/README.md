# Thunai AI frontend (Flutter)

Minimal shell created in F03 (Flutter 3.41.6, platforms: android, web). No product screens yet.

| Path | Owner |
|---|---|
| `lib/main.dart`, `lib/core/**` (shell, theme, routing, networking), `lib/shared/**`, `pubspec.yaml` | Abi |
| `lib/features/voice/**` | Janet |
| `lib/features/support/**` | Rishi |

```powershell
cd frontend
flutter pub get
flutter analyze
flutter test
flutter run -d chrome --dart-define=THUNAI_API_BASE_URL=http://127.0.0.1:8000
```
