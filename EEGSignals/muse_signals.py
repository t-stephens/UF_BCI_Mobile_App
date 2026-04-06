import pylsl
import time
import numpy as np
from scipy.signal import welch
import csv

class Band:
	Delta = 0 # 0.5-4 Hz
	Theta = 1 #4-8 Hz
	Alpha = 2 #8-13 Hz
	Beta = 3 #13-30 Hz
	Gamma = 4 #30-100 Hz
# Length of EEG data buffer (in seconds)
# 15 seconds, pulled from Nick's research - NIH Paper - Kim & Choi (2020): EEG-Based Emotion Classification Using LSTM with Attention Mechanism
BUFFER_LENGTH = 15
# Length of eppchs used to compute the FFT (in seconds)
EPOCH_LENGTH = 1
# Amount of overlap between two consecutive epochs (in seconds)
OVERLAP_LENGTH = 0.8
# Amount to shift the start of each next consecutive epoch 
SHIFT_LENGTH = EPOCH_LENGTH - OVERLAP_LENGTH

#index of channels to be used
# 0 = left ear/'TP9', 1 = left forehead/'AF7', 2 = right forehead/'AF8', 3 = right ear/'TP10'
channels = ['TP9', 'AF7', 'AF8', 'TP10']



def find_stream(stream_type="EEG", timeout=10):
	print(f"Searching for {stream_type} signals...")
	streams = pylsl.resolve_streams(wait_time=timeout)
	EEG_filtered = []
	for s in streams:
		if s.type() == stream_type:
			EEG_filtered.append(s)
	streams = EEG_filtered
	if not streams:
		raise RuntimeError(f"No {stream_type} signals found")
	return pylsl.StreamInlet(streams[0])

def display_raw_data(inlet, fs):
	start_time = time.time()
	while time.time() - start_time < 10:
		# 1 second chunk of data
		EEG_data, timestamp = inlet.pull_chunk(timeout=1, max_samples=fs)
		if len(EEG_data) == 0:
			print("No data received, ensure Muse connected to BlueMuse")
			time.sleep(1)
			continue
		data = np.array(EEG_data)
		# grabs four channels of the last sample in the 1 second time chunk
		last_sample = data[-1, :]
		print(f"Timestamp: {timestamp[-1]:.3f}")
		for i, name in enumerate(channels):
			print(f" {name}: {last_sample[i]:.3f} uV")
		print("--------")
		
		time.sleep(1)

# Current connection_range (+/- 200 uV)
# *** NEED TO DO TESTS FOR WHAT A GOOD CONNECTION RANGE IS ***
def test_headband_connection(inlet, fs):
	start_time = time.time()
	# check connection every second
	while time.time() - start_time < 10:
		# 1 second chunk of data
		EEG_data, timestamp = inlet.pull_chunk(timeout=1, max_samples=fs)
		if len(EEG_data) == 0:
			print("No data received, ensure Muse connected to BlueMuse")
			time.sleep(1)
			continue
		data = np.array(EEG_data)
		connection_good = True
		print("Connection Check:")
		for i, name in enumerate(channels):
			cahnnel_data = data[:, i]
			# Checks if the connection is way out of range
			is_clipping = np.any(np.abs(channel_data) >= 1000)
			# check if it is flat value (e.g. no contact at all)
			is_flat = np.std(channel_data) < 5
			# checks if it is in a good range
			in_range = np.all(np.abs(channel_data) <= 200)
			if is_clipping:
				print(f"{name} Channel has poor connection")
				connection_good = False 
			elif is_flat:
				print(f"{name} Channel has no contact with skin")
				connection_good = False
			elif not in_range:
				print(f"{name} Channel has noisy connection")
				connection_good = False
			else:
				print(f"{name} Channel has good connection")
		if all_good:
			print("\nAll channels connected successfully!")
			return True
        
		time.sleep(1)

	print("\nTimeout: please readjust your headset and try again")
	return False

def update_buffer(EEG_buffer, new_samples):
	# convert to numpy arrays
	new_samples = np.array(new_samples)
	# get num samples
	num_sample = new_samples.shape[0]
	# shift all data in buffer to the left (make room for new data)
	EEG_buffer = np.roll(EEG_buffer, -num_sample, axis=0)
	# overwrites buffer with new data
	EEG_buffer[-num_sample:, :] = new_samples
	return EEG_buffer

def get_new_data_from_buffer(EEG_buffer, num_samples):
	epoch = EEG_buffer[-num_samples:, :]
	return epoch

# MuseS samples at 256 Hz = 256 samples every second = 256 samples every epoch
def get_band_powers(epoch, fs):
	# epoch shape (256, 4) - 256 channels, 4 channels
	# shape will be (4, 5) - 4 channels, 5 bands
	band_powers = np.zeros((epoch.shape[1], 5))
	# loop through each channel
	for channel in range (epoch.shape[1]):
		# get channel data from every row
		channel_data = epoch[:, channel]
		# Welch's method
		# Computes FFT on each chunk, averages them together
		# freqs = array of frequency values
		# psd = power at each frequency
		freqs, psd = welch(channel_data, fs=fs, nperseg=fs)
		# mask for our delta defined frequency
		delta_mask = np.logical_and(freqs >= 0.5, freqs <= 4)
		band_powers[channel, Band.Delta] = np.mean(psd[delta_mask])
		# theta
		theta_mask = np.logical_and(freqs >= 4, freqs <= 8)
		band_powers[channel, Band.Theta] = np.mean(psd[theta_mask])
		# alpha
		alpha_mask = np.logical_and(freqs >= 8, freqs <= 13)
		band_powers[channel, Band.Alpha] = np.mean(psd[alpha_mask])
		# beta
		beta_mask = np.logical_and(freqs >= 13, freqs <= 30)
		band_powers[channel, Band.Beta] = np.mean(psd[beta_mask])
		# gamma
		gamma_mask = np.logical_and(freqs >= 30, freqs <= 100)
		band_powers[channel, Band.Gamma] = np.mean(psd[gamma_mask])
	# calculates the mean of each power value in each channel
	# result will be: [delta_power, theta_power, alpha_power, beta_power, gamma_power]
	return np.mean(band_powers, axis=0)

def engagement_formula(theta, alpha, beta):
	engagement = beta / (alpha + theta + 0.0001)
	return engagement

# will pull a 2 min (can change this) data, getting band_powers, and storing them in a CSV
def get_baseline(inlet, fs, user_id):
	filename = f"baseline_{user_id}_{int(time.time())}.csv"
	EEG_buffer = np.zeros((int(fs*BUFFER_LENGTH), 4))

	# initialize file  
	csv_file = open(filename, "w", newline="")
	writer = csv.writer(csv_file)
	writer.writerow([
		"Timestamp", "delta", "theta", "alpha", "beta", "gamma", "engagement"
	])
	print(f"Starting baseline collection")
	start_time = time.time()
	# 120 for 2 min runtime
	try:
		while time.time() - start_time < 120:
			EEG_data, timestamp = inlet.pull_chunk(timeout=1, max_samples=int(SHIFT_LENGTH*fs))
			if len(EEG_data) == 0:
				continue
			EEG_buffer = update_buffer(EEG_buffer, EEG_data)
			epoch = get_new_data_from_buffer(EEG_buffer, int(EPOCH_LENGTH * fs))
			band_powers = get_band_powers(epoch, fs)
			engagement = engagement_formula(band_powers[Band.Theta], band_powers[Band.Alpha], band_powers[Band.Beta])
			writer.writerow([
				timestamp[-1],
				band_powers[Band.Delta],
				band_powers[Band.Theta],
				band_powers[Band.Alpha],
				band_powers[Band.Beta],
				band_powers[Band.Gamma],
				engagement
			])
			elapsed = time.time() - start_time
			# *** WE can also get a PERCENTAGE if we wanted to do a percentage bar type thing ***
			if int(elapsed) % 5 == 0 and elapsed != last_print_time:
				print(f"{int(elapsed)}s / 120s has elaped")
				last_print_time = elasped
	finally:
		csv_file.close()
		print(f"\n Baseline complete. Check {filename} exists")
	return filename


	





def main():
	inlet = find_stream("EEG")
	fs = int(inlet.info().nominal_srate()) # should return the 256 Hz sampling rate
	
	# Display ten seconds of raw_data pulled from each Channel
	display_raw_data(inlet, fs)
	# Can run LSTM model on this data
	# *** CAN ASK USERS TO RELAX, GET EXCITED, ETC.. ***
	baseline_file = get_baseline(inlet, fs, user_id="tyler")
	# if not test_headband_connection(inlet, fs)
	#	 return
	
	print ("Found stream, displaying EEG signals: \n")
	
	# size (5 seconds * 256 samples, 4 channels)
	EEG_buffer = np.zeros((int(fs*BUFFER_LENGTH), 4))
	
	while True:
		# pull chunk of new samples based on shift length
		EEG_data, timestamp = inlet.pull_chunk(timeout=1, max_samples=int(SHIFT_LENGTH*fs))
		
		if len(EEG_data) == 0:
			continue
		
		EEG_buffer = update_buffer(EEG_buffer, EEG_data)
		epoch = get_new_data_from_buffer(EEG_buffer, int(EPOCH_LENGTH * fs))
		band_powers = get_band_powers(epoch, fs)
		engagement = engagement_formula(band_powers[Band.Theta], band_powers[Band.Alpha], band_powers[Band.Beta])

		print(f"Timestamp: {timestamp[-1]:.3f}")
		print(f"Delta:      {band_powers[Band.Delta]:.3f}")
		print(f"Theta:      {band_powers[Band.Theta]:.3f}")
		print(f"Alpha:      {band_powers[Band.Alpha]:.3f}")
		print(f"Beta:       {band_powers[Band.Beta]:.3f}")
		print(f"Gamma:      {band_powers[Band.Gamma]:.3f}")
		print(f"Engagement: {engagement:.3f}")
		print("---------------------")
		time.sleep(0.5)
	
if __name__ == "__main__":
	main()
