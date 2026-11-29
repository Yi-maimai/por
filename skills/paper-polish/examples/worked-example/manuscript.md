# Results

In order to evaluate the performance of the proposed method, we conducted experiments on three benchmark datasets. It is important to note that the results show a a clear improvement over the baseline [12]. The accuracy increased from 84.2% to 87.6% , which is significant. Some studies have reported similar trends (Zhang et al, 2019). We think that this may indicate that the residual connections help the optimization.

However, this effect was not observed in the small dataset, and we can't rule out the possibility that the model overfits. The training time was very long, which makes a lot of experiments hard to run.

# Discussion

The proposed method reaches 87.6% accuracy on the main benchmark. These results suggest that the shortcut connections are beneficial, but the gain may depend on the dataset size.
