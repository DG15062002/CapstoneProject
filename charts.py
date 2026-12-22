"""Part C charts. Functions return Figures and never save image files."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd

METROS=['Bengaluru','Delhi','Hyderabad','Mumbai']

def chart_city_bar(tickets):
    closed=tickets.loc[tickets.resolution_hours.notna() & tickets.city.isin(METROS)]
    means=closed.groupby('city').resolution_hours.mean().reindex(METROS)
    fig,ax=plt.subplots(figsize=(8,5))
    ax.bar(means.index,means.values,color='#377eb8')
    ax.set_ylim(bottom=0)
    ax.set_ylabel('Mean resolution time (hours)')
    ax.set_title(f"Mean resolution across 4 metro cities: {means.mean():.1f} hours")
    ax.tick_params(axis='x',rotation=20)
    fig.tight_layout()
    return fig

def chart_resolution_hist(tickets):
    values=tickets.resolution_hours.dropna()
    fig,ax=plt.subplots(figsize=(8,5))
    ax.hist(values,bins=30,color='#4daf4a',edgecolor='white')
    ax.set_xlabel('Resolution time (hours)'); ax.set_ylabel('Closed tickets')
    ax.set_title(f'Resolution times: median {values.median():.1f} hours')
    fig.tight_layout()
    return fig

def chart_corr_heatmap(features):
    numeric=features.select_dtypes(include='number')
    corr=numeric.corr()
    fig,ax=plt.subplots(figsize=(10,8))
    im=ax.imshow(corr.to_numpy(),vmin=-1,vmax=1,cmap='coolwarm',aspect='auto')
    ax.set_xticks(range(len(corr.columns)),corr.columns,rotation=90,fontsize=7)
    ax.set_yticks(range(len(corr.index)),corr.index,fontsize=7)
    ax.set_title(f'Correlation matrix across {len(corr.columns)} numeric features')
    fig.colorbar(im,ax=ax,label='Correlation')
    fig.tight_layout()
    return fig
