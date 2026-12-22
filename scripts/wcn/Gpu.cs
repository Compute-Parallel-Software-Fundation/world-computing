using System;
using System.Runtime.InteropServices;
using System.Threading;

[assembly: DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
static class Gpu
{
    const string Cl = "OpenCL.dll", Nv = "nvml.dll";
    const int N = 512, Rows = 128, Slice = 16;
    const string Source = @"
        __kernel void product(__global const float *a, __global const float *b, __global float *c) {
            int x=get_global_id(0), y=get_global_id(1);
            float v=0;
            for(int k=0;k<512;k++) v+=a[y*512+k]*b[k*512+x];
            c[y*512+x]=v;
        }";

    [DllImport(Nv)] static extern int nvmlInit_v2();
    [DllImport(Nv)] static extern int nvmlShutdown();
    [DllImport(Nv)] static extern int nvmlDeviceGetHandleByUUID(string uuid, out IntPtr device);
    [DllImport(Nv)] static extern int nvmlDeviceGetTemperature(IntPtr device, uint sensor, out uint degrees);
    [DllImport(Nv)] static extern int nvmlDeviceGetMemoryInfo(IntPtr device, [Out] ulong[] memory);
    [DllImport(Cl)] static extern int clGetPlatformIDs(uint n, [Out] IntPtr[] platforms, out uint count);
    [DllImport(Cl)] static extern int clGetDeviceIDs(IntPtr platform, ulong type, uint n, [Out] IntPtr[] devices, out uint count);
    [DllImport(Cl)] static extern int clGetDeviceInfo(IntPtr device, uint key, long size, [Out] byte[] data, IntPtr length);
    [DllImport(Cl)] static extern IntPtr clCreateContext(IntPtr props, uint count, ref IntPtr device, IntPtr callback, IntPtr user, out int error);
    [DllImport(Cl)] static extern IntPtr clCreateCommandQueue(IntPtr context, IntPtr device, ulong flags, out int error);
    [DllImport(Cl)] static extern IntPtr clCreateProgramWithSource(IntPtr context, uint count, [MarshalAs(UnmanagedType.LPArray, ArraySubType=UnmanagedType.LPStr)] string[] source, IntPtr lengths, out int error);
    [DllImport(Cl)] static extern int clBuildProgram(IntPtr program, uint count, IntPtr devices, string options, IntPtr callback, IntPtr user);
    [DllImport(Cl)] static extern IntPtr clCreateKernel(IntPtr program, string name, out int error);
    [DllImport(Cl)] static extern IntPtr clCreateBuffer(IntPtr context, ulong flags, long size, float[] values, out int error);
    [DllImport(Cl)] static extern int clSetKernelArg(IntPtr kernel, uint index, long size, ref IntPtr value);
    [DllImport(Cl)] static extern int clEnqueueNDRangeKernel(IntPtr queue, IntPtr kernel, uint dim, long[] offset, long[] global, IntPtr local, uint count, IntPtr events, out IntPtr result);
    [DllImport(Cl)] static extern int clWaitForEvents(uint count, ref IntPtr evt);
    [DllImport(Cl)] static extern int clGetEventProfilingInfo(IntPtr evt, uint key, long size, out ulong value, IntPtr length);
    [DllImport(Cl)] static extern int clEnqueueReadBuffer(IntPtr queue, IntPtr buffer, uint blocking, long offset, long size, [Out] float[] data, uint count, IntPtr events, IntPtr evt);
    [DllImport(Cl)] static extern int clReleaseEvent(IntPtr evt);
    [DllImport(Cl)] static extern int clReleaseMemObject(IntPtr buffer);
    [DllImport(Cl)] static extern int clReleaseKernel(IntPtr kernel);
    [DllImport(Cl)] static extern int clReleaseProgram(IntPtr program);
    [DllImport(Cl)] static extern int clReleaseCommandQueue(IntPtr queue);
    [DllImport(Cl)] static extern int clReleaseContext(IntPtr context);

    static void Check(int error, string stage)
    {
        if (error != 0) throw new InvalidOperationException(stage + " : erreur " + error);
    }

    static IntPtr Find(out IntPtr sensor)
    {
        uint count;
        var platforms = new IntPtr[16];
        Check(clGetPlatformIDs(16, platforms, out count), "Plateformes OpenCL");
        foreach (var platform in platforms)
        {
            if (platform == IntPtr.Zero) break;
            var devices = new IntPtr[16];
            if (clGetDeviceIDs(platform, 4, 16, devices, out count) != 0) continue;
            foreach (var device in devices)
            {
                if (device == IntPtr.Zero) break;
                var vendor = new byte[4];
                var uuid = new byte[16];
                // CL_DEVICE_VENDOR_ID et CL_DEVICE_UUID_KHR : ne jamais supposer que les indices NVML correspondent.
                if (clGetDeviceInfo(device, 0x1001, 4, vendor, IntPtr.Zero) != 0 || BitConverter.ToUInt32(vendor, 0) != 0x10de) continue;
                if (clGetDeviceInfo(device, 0x106A, 16, uuid, IntPtr.Zero) != 0) continue;
                string id = Guid.ParseExact(BitConverter.ToString(uuid).Replace("-", ""), "N").ToString("D");
                if (nvmlDeviceGetHandleByUUID("GPU-" + id, out sensor) == 0) return device;
            }
        }
        throw new InvalidOperationException("Aucun GPU NVIDIA OpenCL avec sonde NVML correspondante.");
    }

    static void Guard(IntPtr sensor, CancellationToken cancel)
    {
        cancel.ThrowIfCancellationRequested();
        uint degrees;
        Check(nvmlDeviceGetTemperature(sensor, 0, out degrees), "Température NVML");
        if (degrees >= 80) throw new InvalidOperationException("Seuil thermique atteint (80 °C).");
        var memory = new ulong[3];
        Check(nvmlDeviceGetMemoryInfo(sensor, memory), "Mémoire NVML");
        if (memory[1] < 512UL * 1024 * 1024) throw new InvalidOperationException("Moins de 512 Mio libres sur le GPU.");
    }

    public static string Run(int batch, CancellationToken cancel, out int micros)
    {
        if (batch < 0 || batch > 3) throw new ArgumentOutOfRangeException("batch");
        cancel.ThrowIfCancellationRequested();
        Check(nvmlInit_v2(), "Initialisation NVML");
        IntPtr context = IntPtr.Zero, queue = IntPtr.Zero, program = IntPtr.Zero, kernel = IntPtr.Zero;
        var buffers = new IntPtr[3];
        try
        {
            IntPtr sensor;
            IntPtr device = Find(out sensor);
            Guard(sensor, cancel);
            int error;
            context = clCreateContext(IntPtr.Zero, 1, ref device, IntPtr.Zero, IntPtr.Zero, out error);
            Check(error, "Contexte");
            queue = clCreateCommandQueue(context, device, 2, out error);
            Check(error, "File OpenCL");
            program = clCreateProgramWithSource(context, 1, new[] { Source }, IntPtr.Zero, out error);
            Check(error, "Programme");
            Check(clBuildProgram(program, 0, IntPtr.Zero, "", IntPtr.Zero, IntPtr.Zero), "Compilation OpenCL");
            kernel = clCreateKernel(program, "product", out error);
            Check(error, "Noyau");
            float[] a = new float[Rows*N], b = new float[N*N], c = new float[Rows*N];
            for (int i=0; i<a.Length; i++) a[i] = 1 + (batch*Rows + i/N)%7;
            for (int i=0; i<b.Length; i++) b[i] = 1 + (i%N)%5;
            Guard(sensor, cancel);
            for (uint i=0; i<3; i++)
            {
                float[] values = i == 0 ? a : i == 1 ? b : null;
                // CL_MEM_READ_ONLY | CL_MEM_COPY_HOST_PTR pour A/B, CL_MEM_WRITE_ONLY pour C.
                buffers[i] = clCreateBuffer(context, i == 2 ? 2UL : 36UL, 4*(values ?? c).Length, values, out error);
                Check(error, "Allocation GPU");
                Check(clSetKernelArg(kernel, i, IntPtr.Size, ref buffers[i]), "Paramètre GPU");
            }
            ulong elapsed = 0;
            for (int row=0; row<Rows; row+=Slice)
            {
                Guard(sensor, cancel);
                IntPtr evt;
                Check(clEnqueueNDRangeKernel(queue, kernel, 2, new long[]{0,row}, new long[]{N,Slice}, IntPtr.Zero, 0, IntPtr.Zero, out evt), "Calcul GPU");
                try
                {
                    Check(clWaitForEvents(1, ref evt), "Attente GPU");
                    ulong start, end;
                    Check(clGetEventProfilingInfo(evt, 0x1282, 8, out start, IntPtr.Zero), "Début GPU");
                    Check(clGetEventProfilingInfo(evt, 0x1283, 8, out end, IntPtr.Zero), "Fin GPU");
                    if (end <= start) throw new InvalidOperationException("Chronométrage GPU indisponible.");
                    elapsed += end-start;
                }
                finally { clReleaseEvent(evt); }
            }
            Guard(sensor, cancel);
            Check(clEnqueueReadBuffer(queue, buffers[2], 1, 0, c.Length*4, c, 0, IntPtr.Zero, IntPtr.Zero), "Lecture GPU");
            for (int i=0; i<c.Length; i++)
                if (c[i] != N*(1+(batch*Rows+i/N)%7)*(1+(i%N)%5)) throw new InvalidOperationException("Résultat GPU incorrect.");
            if (elapsed > 10000000000UL) throw new InvalidOperationException("Durée GPU hors limites.");
            micros = (int)((elapsed+999)/1000);
            byte[] data = new byte[c.Length*4];
            Buffer.BlockCopy(c, 0, data, 0, data.Length);
            for (int i=0; i<data.Length; i+=4) Array.Reverse(data,i,4);
            return Convert.ToBase64String(data);
        }
        finally
        {
            foreach (var buffer in buffers) if (buffer != IntPtr.Zero) clReleaseMemObject(buffer);
            if (kernel != IntPtr.Zero) clReleaseKernel(kernel);
            if (program != IntPtr.Zero) clReleaseProgram(program);
            if (queue != IntPtr.Zero) clReleaseCommandQueue(queue);
            if (context != IntPtr.Zero) clReleaseContext(context);
            nvmlShutdown();
        }
    }
}
