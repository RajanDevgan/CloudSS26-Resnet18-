
import streamlit as st
import requests
import os
import base64
import json
import time
import numpy as np
import cv2

# Set up page headers
st.set_page_config(page_title="ML Inference Client", page_icon="🧠")
st.title("🧠 ResNet18 Inference serving Client")
st.write("Upload an image below to send a real-time request to your containerized application service.")


uploaded_file = st.file_uploader("Choose a local image...", type=["jpg", "jpeg", "png"])

if uploaded_file is not None:

    file_bytes = np.asarray(bytearray(uploaded_file.read()), dtype=np.uint8)
    im = cv2.imdecode(file_bytes, 1)

    st.image(uploaded_file, caption="Target Input Image", width=350)
    
    im = cv2.resize(im, dsize=(256, 256), interpolation=cv2.INTER_CUBIC)
    encoded = base64.b64encode(cv2.imencode(".jpeg", im)[1].tobytes()).decode("utf-8")
    
    # --- 3. Interactive Request Trigger ---
    if st.button("Execute Inference Request", type="primary"):
        with st.spinner("Processing network request..."):
            t = time.perf_counter()

            target_url = os.getenv("DISPATCHER_URL", "http://localhost:5000/infer")
            
            try:
                response = requests.post(target_url, data=json.dumps({"data": encoded}))
                roundtrip_time = round(time.perf_counter() - t, 3)
                
                if response.status_code == 200:
                    labels = response.json()
                    
                    st.success(f"Response completed in {roundtrip_time} seconds!")
                    st.subheader("Top 5 Predictions Matrix:")
                    
                    # Output classification results cleanly
                    for rank, label in enumerate(labels, 1):
                        st.markdown(f"**{rank}.** `{label}`")
                else:
                    st.error(f"Backend Server Error: HTTP Status {response.status_code}")
                    
            except requests.exceptions.ConnectionError:
                st.error("Connection Refused!")