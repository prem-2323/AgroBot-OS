# Troubleshooting

| Symptom | Diagnostic and recovery |
|---|---|
| Console reconnecting | Confirm backend running at configured origin; open /api/health; check local firewall and Vite proxy. |
| Controls locked | Focus the operator tab, authenticate if hardware mode, and ensure another operator does not hold the lease. Reset E-stop only after resolving the fault. |
| ESP32 offline | Check USB data cable, board power, actual serial device, group permissions, matching firmware and baud. Use /api/health and event logs. Power hardware remains isolated during diagnosis. |
| E-stop after reconnect | Intentional: firmware is latched off and the link must be acknowledged before manual reset. |
| USB camera unavailable | Check /dev/video* and active processes; set camera index and restart. Frame age and availability are reported in Hardware Monitor. |
| Upload fails | Use a decodable JPG/PNG below 10 MiB. Large or invalid files return a structured HTTP error. |
| Uncertain prediction | Take a clear close-up leaf image, avoid motion blur and inspect conditions with an agricultural specialist. |
| Motor direction incorrect | With power isolated, verify physical wiring and actual driver/channel direction mapping. Follow hardware bench acceptance. |
| Theme or connection preference | System Settings applies browser preferences locally. Download a deployment .env for startup configuration. |
| Pi service failed | Inspect sudo journalctl -u agrobot.service -n 100, environment file, install paths and permissions. |

For Python dependency issues recreate or install into the project virtual environment. For frontend setup run npm ci followed by npm run build in frontend. Use the simulation-only Windows launcher before trying hardware.
