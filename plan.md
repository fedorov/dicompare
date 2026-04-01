I would like to have an implementation of a multi-language dicom testing environment with the following features.
* It should be able to build from source a set of open source dicom libraries, at least including: dcmjs, dcmtk+dcmqi, pydicom+highdicom
* It should build and test each library according to the instructions for that project
* It should use Gemini to look at the tests for these libraries and figure out how to implement those
tests in other libraries or have a no-op test that says that the library doesn't implement those features (e.g. dcmqi builds on dcmtk so dcmtk can't test some features natively)
* It should prepare an easily human readable dashboard for comparing the results
* It should use idc-index to look in IDC for potentially difficult dicom file types that would challenge these tools.
* It should search the web for other freely available dicom instances for testing
* It should have the option to perform statistical sampling of the dicom data across toolkits based on
which IODs and other variations are likely to uncover differences
* It should be able to refer to the DICOM standard to determine which interpretations of dicom data are more technically correct and describe how the different toolkits differ.