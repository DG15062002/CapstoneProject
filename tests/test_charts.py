import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
from charts import chart_city_bar, chart_resolution_hist, chart_corr_heatmap


def has_digit(ax):
    return any(ch.isdigit() for ch in ax.get_title())


def test_city_bar_title_axis_and_legend():
    fig=chart_city_bar(pd.read_csv('data/clean/tickets.csv'))
    try:
        ax=fig.axes[0]
        assert has_digit(ax)
        assert ax.get_ylim()[0] == 0
        assert ax.get_legend() is None
    finally:
        plt.close(fig)


def test_resolution_hist_title_and_bins():
    fig=chart_resolution_hist(pd.read_csv('data/clean/tickets.csv'))
    try:
        ax=fig.axes[0]
        assert has_digit(ax)
        assert len(ax.patches) > 5
    finally:
        plt.close(fig)


def test_corr_heatmap_title():
    fig=chart_corr_heatmap(pd.read_csv('outputs/subscriber_features.csv'))
    try:
        assert has_digit(fig.axes[0])
    finally:
        plt.close(fig)
