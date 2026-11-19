import streamlit as st


# Esto sirve para crear una variable global persistente `thing`. Es igual para todos los usuarios y sesiones. 
@st.cache_resource
def generate_global_thing(): 
    return []
thing = generate_global_thing()


# Esto sirve para crear una variable persistente para una sola sesión. No se comparte entre los distintos usuarios y sesiones. 
# Realmente, `st.session_state` es un contenedor de variables persistentes de cada usuario. Puedes acceder a ellas con
# ... `st.session_state.nombre_variable`.
if not "user_name" in st.session_state: st.session_state.user_name = None
if not "user_code" in st.session_state: st.session_state.user_code = None


st.title("Manual de Streamlit super guay")
st.header("Desarrollado por David")
st.subheader("En agosto de 2026")
st.write("Esto es un manual con las cosas principales para comenzar con Streamlit")
st.write("Para ejecutar este manual, escribe en la terminal `streamlit run manual_streamlit.py`. Para detenerlo, dale a `Ctrl + C` en la terminal")

st.divider()

if st.button("Clica este botón"): 
    st.write("Muy bien, sorpresa")

if st.button("Refrescar página"): 
    st.rerun()


st.divider()

st.write("Ahora el texto se divide en dos columnas")
col1, col2 = st.columns(2)

with col1: 
    st.write("Esta es la primera columna... ")

with col2: 
    st.write("Y esta es la segunda. ")



