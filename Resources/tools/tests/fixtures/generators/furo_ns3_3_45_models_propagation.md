# 28. Propagation

The *ns-3* `propagation` module defines two generic interfaces, namely `PropagationLossModel` and `PropagationDelayModel`, to model respectively the propagation loss and the propagation delay.

### 28.1.3. LogDistancePropagationLossModel

This model implements a log distance propagation model.

The reception power is calculated with a so-called log-distance propagation model:

$$
L = L_0 + 10 n \log(\frac{d}{d_0})
$$

where:

> $n$ : the path loss distance exponent
>
> $d_0$ : reference distance (m)
>
> $L_0$ : path loss at reference distance (dB)
>
> $d$ : - distance (m)
>
> $L$ : path loss (dB)

When the path loss is requested at a distance smaller than the reference distance, the tx power is returned.

### 28.2.1. ThreeGppChannelConditionModel

This is the base class for the 3GPP channel condition models. It provides the possibility to update the condition of each channel periodically, after a given time period which can be configured through the attribute “UpdatePeriod”. If “UpdatePeriod” is set to 0, the channel condition is never updated. It has five derived classes implementing the channel condition models described in 3GPP TR 38.901 [[38901]](#id40) for different propagation scenarios.

#### 28.2.1.1. ThreeGppRmaChannelConditionModel

This class implements the statistical channel condition model described in 3GPP TR 38.901 [[38901]](#id40), Table 7.4.2-1, for the RMa scenario.

#### 28.2.1.2. ThreeGppUmaChannelConditionModel

This class implements the statistical channel condition model described in 3GPP TR 38.901 [[38901]](#id40), Table 7.4.2-1, for the UMa scenario.

#### 28.2.1.3. ThreeGppUmiStreetCanyonChannelConditionModel

This class implements the statistical channel condition model described in 3GPP TR 38.901 [[38901]](#id40), Table 7.4.2-1, for the UMi-Street Canyon scenario.

#### 28.2.1.4. ThreeGppIndoorMixedOfficeChannelConditionModel

This class implements the statistical channel condition model described in 3GPP TR 38.901 [[38901]](#id40), Table 7.4.2-1, for the Indoor-Mixed office scenario.

#### 28.2.1.5. ThreeGppIndoorOpenOfficeChannelConditionModel

This class implements the statistical channel condition model described in 3GPP TR 38.901 [[38901]](#id40), Table 7.4.2-1, for the Indoor-Open office scenario.

## 28.5. References

[[friis](#id2)] Friis, H.T., “A Note on a Simple Transmission Formula,” Proceedings of the IRE , vol.34, no.5, pp.254,256, May 1946

[[hata](#id3)] M.Hata, “Empirical formula for propagation loss in land mobile radio services”, IEEE Trans. on Vehicular Technology, vol. 29, pp. 317-325, 1980

[[cost231](#id4)] “Digital Mobile Radio: COST 231 View on the Evolution Towards 3rd Generation Systems”, Commission of the European Communities, L-2920, Luxembourg, 1989

[[walfisch](#id6)] J.Walfisch and H.L. Bertoni, “A Theoretical model of UHF propagation in urban environments,” in IEEE Trans. Antennas Propagat., vol.36, 1988, pp.1788- 1796

[[ikegami](#id7)] F.Ikegami, T.Takeuchi, and S.Yoshida, “Theoretical prediction of mean field strength for Urban Mobile Radio”, in IEEE Trans. Antennas Propagat., Vol.39, No.3, 1991

[[kun2600mhz](#id8)] Sun Kun, Wang Ping, Li Yingze, “Path loss models for suburban scenario at 2.3GHz, 2.6GHz and 3.5GHz”, in Proc. of the 8th International Symposium on Antennas, Propagation and EM Theory (ISAPE), Kunming, China, Nov 2008.

[[38901](#id9)] 3GPP. 2018. TR 38.901, Study on channel model for frequencies from 0.5 to 100 GHz, V15.0.0. (2018-06).

[[37885](#id35)] 3GPP. 2019. TR 37.885, Study on evaluation methodology of new Vehicle-to-Everything (V2X) use cases for LTE and NR, V15.3.0. (2019-06).

[[Boban2016Modeling](#id37)] M. Boban, X. Gong, and W. Xu, “Modeling the evolution of line-of-sight blockage for V2V channels,” in IEEE 84th Vehicular Technology Conference (VTC-Fall), 2016.

[[38811](#id16)] 3GPP. 2018. TR 38.811, Study on New Radio (NR) to support non-terrestrial networks, V15.4.0. (2020-09).
