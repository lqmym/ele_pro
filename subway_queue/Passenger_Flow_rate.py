import pandas as pd
import matplotlib.pyplot as plt

# 读取
df = pd.read_csv('./subway_queue/subway_exit_log.csv', parse_dates=['ExitTime'])

# 按分钟重采样，看流量波形
df.set_index('ExitTime').resample('1Min').count()['UserID'].plot(figsize=(12, 5))
plt.title("Passenger Flow Rate (Check for Waves)")
plt.ylabel("Passengers per Minute")
plt.show()