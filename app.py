"""Offline Streamlit care assistant. No secrets, network, URL, tunnel or deployment setup."""
import json
import streamlit as st
from guards import guard
from rag import build_chunks,embed_chunks,answer_question,FALLBACK,REFUSAL
import pandas as pd

st.title('Care Assistant')

@st.cache_resource
def chunk_store():
    articles=pd.read_csv('data/kb_articles.csv')
    chunks=build_chunks(articles,'article')
    return chunks,embed_chunks(chunks)

st.session_state.setdefault('history',[])
question=st.text_input('Ask the care desk',key='question')
if st.button('Ask',key='ask'):
    decision=guard(question)
    if decision!='allow':
        outcome='Blocked: '+decision
        st.warning(outcome)
    else:
        with open('outputs/rag_choice.json',encoding='utf-8') as f: config=json.load(f)
        chunks,embeddings=chunk_store()
        answer=answer_question(question,chunks,embeddings,config['strategy'],config['k'],config['threshold'])
        if answer in (FALLBACK,REFUSAL):
            outcome=answer; st.error(answer)
        else:
            outcome=answer; st.success(answer)
    st.session_state.history.append({'question':question,'outcome':outcome})

st.sidebar.markdown('## Question history')
for item in st.session_state.history:
    st.sidebar.markdown(f"**Question:** {item['question']}  \n**Outcome:** {item['outcome']}")
    st.sidebar.divider()
