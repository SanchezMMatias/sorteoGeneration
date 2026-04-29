# 🎲 Sorteo de Roles

Una aplicación web desarrollada en **Streamlit** para gestionar la asignación aleatoria y equitativa de roles técnicos dentro de un equipo de trabajo.

## 🧠 Lógica del Sistema de Sorteos

El motor central de esta aplicación (`sorteo_engine.py`) no es un simple `random.choice`. Está diseñado para garantizar una rotación justa y evitar sobrecargas en las mismas personas, siguiendo un conjunto estricto de reglas de negocio:

### 1. Sistema de Ciclos y Rondas
- **Ronda:** Un sorteo individual donde se asignan simultáneamente los 4 roles disponibles (Ingeniero, Analista, QA y Soporte).
- **Ciclo:** Un período que se mantiene abierto hasta que **todas** las personas cargadas en el sistema hayan pasado por **todos** los roles posibles al menos una vez. Cuando este hito se cumple, el ciclo se reinicia y el historial de apariciones vuelve a cero para todos.

### 2. Reglas de Asignación (Restricciones Hard)
- **Sin repeticiones en el ciclo:** Si "Ana" salió como QA en el Ciclo 1, el motor la excluye como candidata para QA en todos los sorteos futuros hasta que el ciclo se reinicie.
- **Sin multi-rol en la misma ronda:** Una persona no puede ser seleccionada para dos roles distintos en el mismo sorteo. El sistema mantiene un registro en memoria durante el sorteo para asegurar exclusividad.

### 3. Selección Aleatoria Ponderada (Probabilidad Dinámica)
Para evitar que una misma persona (que aún tiene roles pendientes) salga sorteada repetidamente en diferentes rondas seguidas, el sistema ajusta matemáticamente las probabilidades de ser elegido:
- Se calcula una **ponderación inversa** basada en la cantidad de veces que una persona ya apareció en el ciclo actual.
- Fórmua de peso: `Peso = (Máxima cantidad de apariciones de cualquier usuario + 1) - Apariciones de la persona`.
- **Resultado:** Quienes menos han salido en el ciclo tienen mayores probabilidades (más tickets en la bolsa) de ser seleccionados, mientras que quienes ya salieron varias veces ven sus probabilidades drásticamente reducidas, aunque no anuladas (salvo para el rol específico que ya cubrieron).

---

## 🛠️ Arquitectura y Persistencia

La aplicación está diseñada para ser desplegada en entornos de nube efímeros (como **Render**), donde el disco local se borra en cada reinicio.

- **Base de Datos:** Utiliza **PostgreSQL** (configurado nativamente para Neon Tech).
- **Modelo de Datos:** En lugar de migraciones complejas, todo el estado se guarda en un campo `JSONB` en una tabla llamada `sorteo_historial`. Esto permite máxima flexibilidad en la estructura de datos sin sacrificar la persistencia duradera.
- **Operaciones:** En cada sorteo exitoso, el estado se actualiza en la base de datos mediante un esquema transaccional de tipo *Upsert* (Update or Insert).

## 🚀 Despliegue y Uso Local

### Requisitos
- Python 3.9+
- Una base de datos PostgreSQL (ej. Neon.tech)

### Instalación
```bash
pip install -r requirements.txt
```

### Configuración
Copiar el archivo de entorno y configurar el string de conexión:
```bash
cp .env.example .env
# O en el entorno de Streamlit:
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```
Agregar la URL de PostgreSQL en el archivo copiado:
`DATABASE_URL=postgresql://usuario:password@host/dbname?sslmode=require`

### Ejecución
```bash
python -m streamlit run app.py --server.port 8502
```

## 🎮 Interfaz
1. **Carga de personas:** Sube un archivo JSON estructurado con `nombre` y `apellido` desde el panel lateral.
2. **Sorteo:** Presiona el botón principal. Una animación de ruleta presentará la ilusión de aleatoriedad antes de congelarse en los 4 afortunados.
3. **Métricas:** Explora las pestañas inferiores para revisar la tabla de posiciones (quién salió más veces) y el registro histórico exacto de cada ronda.
